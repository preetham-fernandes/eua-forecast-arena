"""Data layer: load, clean, align, transform and validate the EUA modelling dataset.

Owner: Member 1. Downstream modules should only call `load_data()`, `split_dataset()`
and `max_evaluation_size()`; they never need to touch raw files or edit the data.

Pipeline
--------
1. EUA closing prices come from the untouched raw CSV (data/raw).
2. Regressor prices (Brent, VIX, TTF, Euro STOXX 50) come from a frozen snapshot in
   data/raw (CSV + metadata JSON). Normal execution NEVER touches the network. The
   snapshot is only (re)created by an explicit refresh:
       python -m forecastlab.data --refresh-snapshot
3. Regressor prices are forward-filled onto the EUA trading calendar (the target
   calendar is never altered), for at most `config.MAX_STALENESS_DAYS` calendar days
   since the last real observation. Days on which a regressor market was closed get a
   zero return.
4. Log returns in percent are computed: r_t = 100 * ln(P_t / P_{t-1}).
5. Regressor returns are lagged by `config.LAG` days. The squared EUA return
   (realised-variance proxy) is added.
6. `ttf_month_end_lag1` marks EUA days whose lagged TTF window contains the last
   observed TTF trading day of a month: a POTENTIAL contract-rollover indicator, not a
   verified one. TTF returns are NOT altered.
7. The sample is cut to [SAMPLE_START, SAMPLE_END], rows lost to the lag are dropped
   and the result is validated.

Row-count assumption: the modelling dataset has one row per EUA trading date in
[SAMPLE_START, SAMPLE_END] minus `config.LAG` rows lost to the lag. Any other count
means data are missing and raises an error.

Evaluation windows: `split_dataset(df, evaluation_size)` accepts sizes between
`config.MIN_VALID_FORECASTS` and `max_evaluation_size(df)` (rows after
`config.MODEL_SELECTION_CUTOFF`). Horizon-specific validation belongs to the
forecasting engine.

Command line (repository root, with src/ on PYTHONPATH or installed in editable mode):
    python -m forecastlab.data                      # build + write processed file (offline)
    python -m forecastlab.data --refresh-snapshot   # re-download regressors first
"""

import argparse
import json
import logging
import os
import platform
from datetime import datetime, timezone
from importlib import metadata

import numpy as np
import pandas as pd

from . import config as cfg

logger = logging.getLogger(__name__)

__all__ = [
    "load_eua_prices",
    "download_regressor_prices",
    "save_snapshot",
    "download_and_save_snapshot",
    "load_snapshot",
    "build_dataset",
    "validate_dataset",
    "write_processed",
    "load_data",
    "max_evaluation_size",
    "split_dataset",
]

_REFRESH_HINT = "Create or refresh it explicitly with: python -m forecastlab.data --refresh-snapshot"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _ts(d) -> pd.Timestamp:
    return pd.Timestamp(d)


def _clean_series(
    values: pd.Series,
    name: str,
    *,
    allow_missing: bool,
    missing_markers: tuple[str, ...] = (),
) -> pd.Series:
    """Strictly parse a raw price series indexed by date-like values.

    Rejects (before anything is dropped): invalid or duplicate dates, unparseable
    values, infinite values and, if `allow_missing` is False, any missing value.
    Genuinely missing observations (empty cells, NaN, or `missing_markers` such as
    FRED's ".") are removed only when `allow_missing` is True.
    """
    idx = pd.DatetimeIndex(pd.to_datetime(values.index))
    if idx.isna().any():
        raise ValueError(f"{name}: invalid or missing dates.")
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    idx = idx.normalize()
    if idx.duplicated().any():
        dups = [d.date().isoformat() for d in idx[idx.duplicated()][:3]]
        raise ValueError(f"{name}: duplicate dates, e.g. {dups}.")

    raw = pd.Series(values.to_numpy(), index=idx)
    numeric = pd.to_numeric(raw, errors="coerce").astype("float64")

    tokens = {"", *missing_markers}
    unparseable = numeric.isna() & raw.notna() & ~raw.astype(str).str.strip().isin(tokens)
    if unparseable.any():
        bad = [d.date().isoformat() for d in numeric.index[unparseable][:3]]
        raise ValueError(f"{name}: unparseable values, e.g. on {bad}.")
    if np.isinf(numeric.to_numpy()).any():
        raise ValueError(f"{name}: infinite values found.")
    if not allow_missing and numeric.isna().any():
        bad = [d.date().isoformat() for d in numeric.index[numeric.isna()][:3]]
        raise ValueError(f"{name}: missing values, e.g. on {bad}.")

    out = numeric.dropna().sort_index()
    out.index.name = cfg.DATE_COL
    out.name = name
    return out


def _check_price_series(s: pd.Series, label: str) -> None:
    """Raise if a price series cannot support the configured sample."""
    if s.empty:
        raise ValueError(f"{label}: no observations.")
    if not np.isfinite(s.to_numpy(dtype="float64")).all():
        raise ValueError(f"{label}: non-finite prices found.")
    if (s <= 0).any():
        raise ValueError(f"{label}: non-positive prices found; log returns are undefined.")
    if s.index.min() > _ts(cfg.BASE_PRICE_DATE):
        raise ValueError(
            f"{label}: first observation {s.index.min().date()} is after the base date "
            f"{cfg.BASE_PRICE_DATE}; the first lagged return cannot be built."
        )
    tolerance = pd.Timedelta(days=cfg.MAX_STALENESS_DAYS)
    if s.index.max() < _ts(cfg.SAMPLE_END) - tolerance:
        raise ValueError(
            f"{label}: last observation {s.index.max().date()} is more than "
            f"{cfg.MAX_STALENESS_DAYS} days before SAMPLE_END ({cfg.SAMPLE_END})."
        )


# --------------------------------------------------------------------------- #
# EUA prices
# --------------------------------------------------------------------------- #
def load_eua_prices() -> pd.Series:
    """Load EUA closing prices from the raw CSV, from BASE_PRICE_DATE to SAMPLE_END."""
    if not cfg.EUA_RAW_PATH.exists():
        raise FileNotFoundError(f"Raw EUA file not found: {cfg.EUA_RAW_PATH}")

    raw = pd.read_csv(
        cfg.EUA_RAW_PATH,
        usecols=[cfg.EUA_DATE_COLUMN, cfg.EUA_PRICE_COLUMN],
        dtype=str,
    )
    if raw.empty:
        raise ValueError("Raw EUA file is empty.")
    dates = pd.to_datetime(raw[cfg.EUA_DATE_COLUMN], format=cfg.EUA_DATE_FORMAT)
    price_text = raw[cfg.EUA_PRICE_COLUMN].str.replace(",", "", regex=False)
    series = pd.Series(price_text.to_numpy(), index=pd.DatetimeIndex(dates))

    s = _clean_series(series, "eua", allow_missing=False)
    s = s[(s.index >= _ts(cfg.BASE_PRICE_DATE)) & (s.index <= _ts(cfg.SAMPLE_END))]
    if s.empty or s.index.min() != _ts(cfg.BASE_PRICE_DATE):
        found = s.index.min().date() if not s.empty else "no data"
        raise ValueError(
            f"EUA file must start on the base date {cfg.BASE_PRICE_DATE}; found {found}."
        )
    _check_price_series(s, "EUA")
    return s


# --------------------------------------------------------------------------- #
# Regressor download (network; only used by an explicit refresh)
# --------------------------------------------------------------------------- #
def _download_fred(spec: cfg.RegressorSpec) -> pd.Series:
    url = (
        f"{cfg.FRED_CSV_URL}?id={spec.identifier}"
        f"&cosd={cfg.DOWNLOAD_START.isoformat()}&coed={cfg.DOWNLOAD_END.isoformat()}"
    )
    frame = pd.read_csv(url)
    values = pd.Series(frame.iloc[:, 1].to_numpy(), index=pd.to_datetime(frame.iloc[:, 0]))
    return _clean_series(values, spec.key, allow_missing=True, missing_markers=(".",))


def _download_yahoo(spec: cfg.RegressorSpec) -> pd.Series:
    import yfinance as yf  # imported lazily: not needed when the snapshot exists

    raw = yf.download(
        spec.identifier,
        start=cfg.DOWNLOAD_START.isoformat(),
        end=cfg.DOWNLOAD_END_EXCLUSIVE.isoformat(),
        auto_adjust=cfg.YAHOO_AUTO_ADJUST,
        progress=False,
    )
    if raw is None or raw.empty:
        raise RuntimeError(f"Yahoo Finance returned no data for {spec.identifier}.")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    return _clean_series(raw[cfg.YAHOO_PRICE_FIELD], spec.key, allow_missing=True)


def download_regressor_prices() -> pd.DataFrame:
    """Download all regressor price series into memory (one column per regressor key)."""
    downloaders = {cfg.SOURCE_FRED: _download_fred, cfg.SOURCE_YAHOO: _download_yahoo}
    series = []
    for spec in cfg.REGRESSORS:
        logger.info("Downloading %s (%s: %s)", spec.key, spec.source, spec.identifier)
        try:
            s = downloaders[spec.source](spec)
            _check_price_series(s, spec.label)
        except Exception as exc:
            raise RuntimeError(
                f"Download or validation failed for {spec.key} "
                f"({spec.source}: {spec.identifier}): {exc}"
            ) from exc
        series.append(s)
    prices = pd.concat(series, axis=1, sort=True)
    prices.index.name = cfg.DATE_COL
    return prices[list(cfg.REGRESSOR_KEYS)]


# --------------------------------------------------------------------------- #
# Snapshot: write (atomic replacement) and load (validated)
# --------------------------------------------------------------------------- #
def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def _build_metadata(prices: pd.DataFrame) -> dict:
    series_meta = {}
    for spec in cfg.REGRESSORS:
        s = prices[spec.key].dropna()
        series_meta[spec.key] = {
            "label": spec.label,
            "source": spec.source,
            "identifier": spec.identifier,
            "description": spec.description,
            "first_observation": s.index.min().date().isoformat(),
            "last_observation": s.index.max().date().isoformat(),
            "n_observations": int(len(s)),
        }
    return {
        "download_date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "download_window": {
            "start": cfg.DOWNLOAD_START.isoformat(),
            "end_inclusive": cfg.DOWNLOAD_END.isoformat(),
        },
        "yahoo_settings": {
            "auto_adjust": cfg.YAHOO_AUTO_ADJUST,
            "price_field": cfg.YAHOO_PRICE_FIELD,
        },
        "environment": {
            "python": platform.python_version(),
            "pandas": _package_version("pandas"),
            "numpy": _package_version("numpy"),
            "yfinance": _package_version("yfinance"),
        },
        "series": series_meta,
    }


def save_snapshot(prices: pd.DataFrame) -> None:
    """Write the snapshot CSV and metadata JSON using temporary files + atomic replace.

    Each file is replaced atomically, so an interrupted write never leaves a half-written
    file. The two replacements are not jointly atomic; if only one succeeds the pair is
    detected as inconsistent by `load_snapshot()` (metadata validation).
    """
    cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
    meta = _build_metadata(prices)

    csv_final, meta_final = cfg.REGRESSOR_SNAPSHOT_PATH, cfg.REGRESSOR_SNAPSHOT_META_PATH
    csv_tmp = csv_final.with_name(csv_final.name + ".tmp")
    meta_tmp = meta_final.with_name(meta_final.name + ".tmp")
    try:
        prices.to_csv(csv_tmp, index_label=cfg.DATE_COL, lineterminator="\n")
        with open(meta_tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(meta, fh, indent=2)
            fh.write("\n")
        os.replace(csv_tmp, csv_final)
        os.replace(meta_tmp, meta_final)
    finally:
        csv_tmp.unlink(missing_ok=True)
        meta_tmp.unlink(missing_ok=True)
    logger.info("Snapshot saved to %s", csv_final)


def download_and_save_snapshot(eua_prices: pd.Series | None = None) -> None:
    """Download, validate and only then replace the snapshot (explicit refresh).

    Any failure (download, validation, candidate dataset build) leaves the existing
    snapshot files untouched.
    """
    eua = eua_prices if eua_prices is not None else load_eua_prices()
    prices = download_regressor_prices()
    candidate = build_dataset(eua, prices)  # validates coverage, staleness, row count
    validate_dataset(candidate)
    save_snapshot(prices)


def _validate_snapshot_metadata(prices: pd.DataFrame, meta: dict) -> None:
    problems = []
    try:
        datetime.fromisoformat(str(meta.get("download_date_utc")))
    except ValueError:
        problems.append("download_date_utc is missing or not ISO formatted")

    series_meta = meta.get("series")
    if not isinstance(series_meta, dict):
        problems.append("'series' section is missing")
    else:
        if set(series_meta) != set(cfg.REGRESSOR_KEYS):
            problems.append(f"series keys {sorted(series_meta)} differ from configured regressors")
        for spec in cfg.REGRESSORS:
            info = series_meta.get(spec.key)
            if not isinstance(info, dict):
                continue
            s = prices[spec.key].dropna()
            expected = {
                "source": spec.source,
                "identifier": spec.identifier,
                "n_observations": int(len(s)),
                "first_observation": s.index.min().date().isoformat(),
                "last_observation": s.index.max().date().isoformat(),
            }
            for field, value in expected.items():
                if info.get(field) != value:
                    problems.append(f"{spec.key}.{field}: metadata {info.get(field)!r} vs {value!r}")
    if problems:
        raise ValueError(
            "Snapshot metadata does not match the snapshot CSV: " + "; ".join(problems) + ". "
            + _REFRESH_HINT
        )


def load_snapshot() -> pd.DataFrame:
    """Load and validate the frozen regressor snapshot (no network access)."""
    csv_path, meta_path = cfg.REGRESSOR_SNAPSHOT_PATH, cfg.REGRESSOR_SNAPSHOT_META_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"Regressor snapshot not found: {csv_path}. {_REFRESH_HINT}")

    frame = pd.read_csv(csv_path, index_col=cfg.DATE_COL, dtype=str)
    if set(frame.columns) != set(cfg.REGRESSOR_KEYS):
        raise ValueError(
            f"Snapshot columns {sorted(frame.columns)} do not match the configured "
            f"regressors {sorted(cfg.REGRESSOR_KEYS)}. {_REFRESH_HINT}"
        )

    series = []
    for spec in cfg.REGRESSORS:
        s = _clean_series(frame[spec.key], spec.key, allow_missing=True)
        _check_price_series(s, spec.label)
        series.append(s)
    prices = pd.concat(series, axis=1, sort=True)
    prices.index.name = cfg.DATE_COL

    if not meta_path.exists():
        raise FileNotFoundError(f"Snapshot metadata not found: {meta_path}. {_REFRESH_HINT}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Snapshot metadata is not valid JSON: {exc}. {_REFRESH_HINT}") from exc
    _validate_snapshot_metadata(prices, meta)
    return prices[list(cfg.REGRESSOR_KEYS)]


# --------------------------------------------------------------------------- #
# Transformations
# --------------------------------------------------------------------------- #
def _forward_fill_to_calendar(
    prices: pd.Series, calendar: pd.DatetimeIndex, label: str
) -> pd.Series:
    """Last available price on or before each calendar date, with a staleness limit.

    Observations on dates outside the calendar (e.g. a day the EUA market was closed)
    are used for the fill, so the last known price is always the most recent one. The
    age of a filled price is the number of calendar days since its last real
    observation; an age above `config.MAX_STALENESS_DAYS` raises an error (exactly the
    limit is allowed).
    """
    s = prices.dropna()
    union = s.index.union(calendar)
    filled = s.reindex(union).ffill().reindex(calendar)
    last_obs = pd.Series(s.index, index=s.index).reindex(union).ffill().reindex(calendar)

    if filled.isna().any():
        first_missing = filled.index[filled.isna()][0].date()
        raise ValueError(f"{label}: no price available on or before {first_missing}.")

    age = np.asarray((calendar - pd.DatetimeIndex(last_obs.to_numpy())).days)
    if age.max() > cfg.MAX_STALENESS_DAYS:
        worst = int(np.argmax(age))
        raise ValueError(
            f"{label}: price on {calendar[worst].date()} is {int(age[worst])} calendar days "
            f"old (limit {cfg.MAX_STALENESS_DAYS})."
        )
    return filled


def _log_return_pct(prices: pd.Series) -> pd.Series:
    return cfg.RETURN_SCALE * np.log(prices).diff()


def _month_end_flag(prices: pd.Series, calendar: pd.DatetimeIndex) -> pd.Series:
    """1 on EUA-calendar days whose return window contains a month-end TTF trading day.

    A month-end day is the last observation of a calendar month in the series' own
    calendar. If that day is not an EUA trading day, the flag is placed on the next
    EUA day, because that is where the forward-filled return captures the move. The
    final (incomplete) month is skipped. This is a potential rollover indicator based
    on the last observed trading day of the month, not a verified roll flag.
    """
    obs = prices.dropna().index
    last_in_month = (
        pd.Series(obs, index=obs).groupby(obs.to_period("M")).max().sort_index().iloc[:-1]
    )
    positions = calendar.searchsorted(pd.DatetimeIndex(last_in_month.to_numpy()), side="left")
    positions = positions[positions < len(calendar)]
    flag = np.zeros(len(calendar), dtype="int8")
    flag[positions] = 1
    return pd.Series(flag, index=calendar, name=cfg.TTF_MONTH_END_COL)


def build_dataset(eua_prices: pd.Series, regressor_prices: pd.DataFrame) -> pd.DataFrame:
    """Build the modelling dataset (columns: config.MODEL_COLUMNS, index: date)."""
    calendar = eua_prices.index

    out = pd.DataFrame(index=calendar)
    eua_ret = _log_return_pct(eua_prices)
    out[cfg.EUA_RET_COL] = eua_ret
    out[cfg.EUA_RET_SQ_COL] = eua_ret**2

    for spec in cfg.REGRESSORS:
        filled = _forward_fill_to_calendar(regressor_prices[spec.key], calendar, spec.label)
        out[spec.lag_col] = _log_return_pct(filled).shift(cfg.LAG)

    flag = _month_end_flag(regressor_prices[cfg.ROLL_FLAG_KEY], calendar)
    out[cfg.TTF_MONTH_END_COL] = flag.shift(cfg.LAG)

    in_sample = (out.index >= _ts(cfg.SAMPLE_START)) & (out.index <= _ts(cfg.SAMPLE_END))
    n_expected = int(in_sample.sum()) - cfg.LAG
    out = out.loc[in_sample].dropna()

    if len(out) != n_expected:
        raise ValueError(
            f"Unexpected row count: {len(out)} rows after alignment, expected {n_expected} "
            f"(sample dates minus {cfg.LAG} lagged row(s)). Check for missing data."
        )

    out[cfg.TTF_MONTH_END_COL] = out[cfg.TTF_MONTH_END_COL].astype("int8")
    out.index.name = cfg.DATE_COL
    return out[list(cfg.MODEL_COLUMNS)]


# --------------------------------------------------------------------------- #
# Validation and persistence
# --------------------------------------------------------------------------- #
def validate_dataset(df: pd.DataFrame) -> None:
    """Raise ValueError listing every problem found in the modelling dataset."""
    problems = []

    if len(df) == 0:
        problems.append("dataset is empty")
    if list(df.columns) != list(cfg.MODEL_COLUMNS):
        problems.append(f"columns are {list(df.columns)}, expected {list(cfg.MODEL_COLUMNS)}")
    if not isinstance(df.index, pd.DatetimeIndex):
        problems.append("index is not a DatetimeIndex")
    else:
        if df.index.name != cfg.DATE_COL:
            problems.append(f"index name is {df.index.name!r}, expected {cfg.DATE_COL!r}")
        if not df.index.is_monotonic_increasing or df.index.has_duplicates:
            problems.append("index is not strictly increasing")
        if len(df) and (
            df.index.min() < _ts(cfg.SAMPLE_START) or df.index.max() > _ts(cfg.SAMPLE_END)
        ):
            problems.append("dates fall outside [SAMPLE_START, SAMPLE_END]")
    if df.isna().any().any():
        problems.append("missing values present")
    if not np.isfinite(df.to_numpy(dtype="float64")).all():
        problems.append("non-finite values present")
    if cfg.EUA_RET_COL in df and cfg.EUA_RET_SQ_COL in df:
        if not np.allclose(df[cfg.EUA_RET_SQ_COL], df[cfg.EUA_RET_COL] ** 2):
            problems.append(f"{cfg.EUA_RET_SQ_COL} is not the square of {cfg.EUA_RET_COL}")
    if cfg.TTF_MONTH_END_COL in df and not df[cfg.TTF_MONTH_END_COL].isin([0, 1]).all():
        problems.append(f"{cfg.TTF_MONTH_END_COL} contains values other than 0/1")

    if problems:
        raise ValueError("Dataset validation failed: " + "; ".join(problems))


def write_processed(df: pd.DataFrame) -> None:
    """Write the processed dataset to data/processed (LF line endings for clean diffs)."""
    cfg.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(cfg.PROCESSED_PATH, index_label=cfg.DATE_COL, lineterminator="\n")
    logger.info("Processed dataset written to %s", cfg.PROCESSED_PATH)


# --------------------------------------------------------------------------- #
# Public entry points
# --------------------------------------------------------------------------- #
def load_data(refresh_snapshot: bool = False, write_processed_file: bool = False) -> pd.DataFrame:
    """Return the validated modelling dataset (the only function other modules need).

    Parameters
    ----------
    refresh_snapshot : bool
        Download the regressors again, validate them and replace the snapshot in
        data/raw. This is the ONLY code path that uses the network. If the download or
        validation fails, the existing snapshot is left unchanged.
    write_processed_file : bool
        Also write the result to data/processed/.

    Raises
    ------
    FileNotFoundError
        If the snapshot (or its metadata) is missing and no refresh was requested.
    ValueError
        If the raw data, snapshot or resulting dataset fail validation.
    """
    eua_prices = load_eua_prices()
    if refresh_snapshot:
        download_and_save_snapshot(eua_prices)
    regressor_prices = load_snapshot()

    df = build_dataset(eua_prices, regressor_prices)
    validate_dataset(df)
    if write_processed_file:
        write_processed(df)
    return df


def max_evaluation_size(df: pd.DataFrame) -> int:
    """Largest allowed evaluation window: the number of rows after the cutoff."""
    return int((df.index > _ts(cfg.MODEL_SELECTION_CUTOFF)).sum())


def split_dataset(
    df: pd.DataFrame, evaluation_size: int | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split into (estimation, evaluation) blocks, preserving time order.

    Default (evaluation_size=None): n_estimation = int(len(df) * ESTIMATION_SHARE).

    If `evaluation_size` is given it must be an integer with
    MIN_VALID_FORECASTS <= evaluation_size <= max_evaluation_size(df). The upper bound
    keeps the model-selection period (up to MODEL_SELECTION_CUTOFF) out of the
    evaluation window. Horizon-specific checks are the forecasting engine's job.
    """
    n = len(df)
    if evaluation_size is None:
        n_est = int(n * cfg.ESTIMATION_SHARE)
    else:
        if isinstance(evaluation_size, bool) or not isinstance(evaluation_size, (int, np.integer)):
            raise TypeError("evaluation_size must be an integer number of observations.")
        lower, upper = cfg.MIN_VALID_FORECASTS, max_evaluation_size(df)
        if upper < lower:
            raise ValueError(
                f"Only {upper} rows lie after the model-selection cutoff "
                f"{cfg.MODEL_SELECTION_CUTOFF}; at least {lower} are required."
            )
        if not lower <= evaluation_size <= upper:
            raise ValueError(
                f"evaluation_size must be between {lower} and {upper} (rows after the "
                f"model-selection cutoff {cfg.MODEL_SELECTION_CUTOFF}); got {evaluation_size}."
            )
        n_est = n - int(evaluation_size)
    if n_est < 1:
        raise ValueError("Estimation window would be empty.")
    return df.iloc[:n_est], df.iloc[n_est:]


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the EUA modelling dataset.")
    parser.add_argument(
        "--refresh-snapshot",
        action="store_true",
        help="download regressor prices again and replace the snapshot in data/raw "
        "(the only option that uses the network)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    try:
        df = load_data(refresh_snapshot=args.refresh_snapshot, write_processed_file=True)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        logger.error("%s", exc)
        return 1

    est, ev = split_dataset(df)
    print(f"Rows: {len(df)} ({df.index.min().date()} to {df.index.max().date()})")
    print(
        f"Default split: estimation {len(est)} "
        f"({est.index.min().date()} to {est.index.max().date()}), "
        f"evaluation {len(ev)} ({ev.index.min().date()} to {ev.index.max().date()})"
    )
    print(
        f"Evaluation size bounds: {cfg.MIN_VALID_FORECASTS} to {max_evaluation_size(df)} "
        f"(model-selection cutoff {cfg.MODEL_SELECTION_CUTOFF})"
    )
    if est.index.max() != _ts(cfg.MODEL_SELECTION_CUTOFF):
        print(
            "WARNING: the default estimation window does not end on MODEL_SELECTION_CUTOFF "
            f"({est.index.max().date()} vs {cfg.MODEL_SELECTION_CUTOFF})."
        )
    print(f"Columns: {', '.join(df.columns)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())