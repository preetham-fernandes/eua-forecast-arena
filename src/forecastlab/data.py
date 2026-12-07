"""Data layer: load, clean, align, transform and validate the EUA modelling dataset.

Owner: Member 1. Downstream modules should only call `load_data()` (and
`split_dataset()`); they never need to touch raw files or edit the data.

Pipeline
--------
1. EUA closing prices come from the untouched raw CSV (data/raw).
2. Regressor prices (Brent, VIX, TTF, Euro STOXX 50) come from a dated snapshot in
   data/raw. If the snapshot is missing (or a refresh is requested) it is downloaded
   from FRED / Yahoo Finance and saved together with a metadata file.
3. Regressor prices are forward-filled onto the EUA trading calendar (the target
   calendar is never altered). Days on which a regressor market was closed get a
   zero return.
4. Log returns in percent are computed: r_t = 100 * ln(P_t / P_{t-1}).
5. Regressor returns are lagged by `config.LAG` days, so every regressor is known at
   the forecast origin. The squared EUA return (realised-variance proxy) is added.
6. A flag marks EUA days whose lagged TTF observation window contains the last TTF
   trading day of a month (continuous-contract roll days). TTF returns are NOT
   altered.
7. The sample is cut to [SAMPLE_START, SAMPLE_END], rows lost to the lag are dropped
   and the result is validated.

Command line (from the repository root, with src/ on PYTHONPATH or the package
installed in editable mode):
    python -m forecastlab.data                      # build + write processed file
    python -m forecastlab.data --refresh-snapshot   # re-download regressors first
"""

import argparse
import json
import logging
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
    "load_snapshot",
    "build_dataset",
    "validate_dataset",
    "write_processed",
    "load_data",
    "split_dataset",
]

_END_TOLERANCE = pd.Timedelta(days=5)  # holidays / publication lag at the sample end


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _ts(d) -> pd.Timestamp:
    return pd.Timestamp(d)


def _clean_series(values: pd.Series, name: str) -> pd.Series:
    """Numeric, tz-naive, normalised, sorted, de-duplicated price series without NaN."""
    s = pd.to_numeric(values, errors="coerce").astype("float64")
    idx = pd.DatetimeIndex(pd.to_datetime(s.index))
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s.index = idx.normalize()
    s.index.name = cfg.DATE_COL
    s = s[~s.index.duplicated(keep="last")].sort_index().dropna()
    s.name = name
    return s


def _check_price_series(s: pd.Series, label: str) -> None:
    """Raise if a price series cannot support the configured sample."""
    if s.empty:
        raise ValueError(f"{label}: no observations.")
    if (s <= 0).any():
        raise ValueError(f"{label}: non-positive prices found; log returns are undefined.")
    if s.index.min() > _ts(cfg.BASE_PRICE_DATE):
        raise ValueError(
            f"{label}: first observation {s.index.min().date()} is after the base date "
            f"{cfg.BASE_PRICE_DATE}; the first lagged return cannot be built."
        )
    if s.index.max() < _ts(cfg.SAMPLE_END) - _END_TOLERANCE:
        raise ValueError(
            f"{label}: last observation {s.index.max().date()} is more than "
            f"{_END_TOLERANCE.days} days before SAMPLE_END ({cfg.SAMPLE_END})."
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
    dates = pd.to_datetime(raw[cfg.EUA_DATE_COLUMN], format=cfg.EUA_DATE_FORMAT)
    prices = pd.to_numeric(
        raw[cfg.EUA_PRICE_COLUMN].str.replace(",", "", regex=False), errors="raise"
    )
    series = pd.Series(prices.to_numpy(), index=pd.DatetimeIndex(dates))
    if series.index.duplicated().any():
        raise ValueError("Duplicate dates in the raw EUA file.")

    s = _clean_series(series, "eua")
    s = s[(s.index >= _ts(cfg.BASE_PRICE_DATE)) & (s.index <= _ts(cfg.SAMPLE_END))]
    if s.index.min() != _ts(cfg.BASE_PRICE_DATE):
        raise ValueError(
            f"EUA file must start on the base date {cfg.BASE_PRICE_DATE}; "
            f"found {s.index.min().date()}."
        )
    _check_price_series(s, "EUA")
    return s


# --------------------------------------------------------------------------- #
# Regressor download and snapshot
# --------------------------------------------------------------------------- #
def _download_fred(spec: cfg.RegressorSpec) -> pd.Series:
    url = (
        f"{cfg.FRED_CSV_URL}?id={spec.identifier}"
        f"&cosd={cfg.DOWNLOAD_START.isoformat()}&coed={cfg.DOWNLOAD_END.isoformat()}"
    )
    frame = pd.read_csv(url)
    values = pd.Series(
        frame.iloc[:, 1].to_numpy(), index=pd.to_datetime(frame.iloc[:, 0])
    )
    return _clean_series(values, spec.key)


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
    return _clean_series(raw[cfg.YAHOO_PRICE_FIELD], spec.key)


def download_regressor_prices() -> pd.DataFrame:
    """Download all regressor price series (one column per regressor key)."""
    downloaders = {cfg.SOURCE_FRED: _download_fred, cfg.SOURCE_YAHOO: _download_yahoo}
    series = []
    for spec in cfg.REGRESSORS:
        logger.info("Downloading %s (%s: %s)", spec.key, spec.source, spec.identifier)
        try:
            s = downloaders[spec.source](spec)
        except Exception as exc:
            raise RuntimeError(
                f"Download failed for {spec.key} ({spec.source}: {spec.identifier}): {exc}"
            ) from exc
        _check_price_series(s, spec.label)
        series.append(s)
    return pd.concat(series, axis=1, sort=True)


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def save_snapshot(prices: pd.DataFrame) -> None:
    """Write the raw regressor snapshot and its metadata file to data/raw."""
    cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
    prices.to_csv(cfg.REGRESSOR_SNAPSHOT_PATH, index_label=cfg.DATE_COL, lineterminator="\n")

    meta = {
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
        "series": {
            spec.key: {
                "label": spec.label,
                "source": spec.source,
                "identifier": spec.identifier,
                "description": spec.description,
                "first_observation": prices[spec.key].dropna().index.min().date().isoformat(),
                "last_observation": prices[spec.key].dropna().index.max().date().isoformat(),
                "n_observations": int(prices[spec.key].notna().sum()),
            }
            for spec in cfg.REGRESSORS
        },
    }
    with open(cfg.REGRESSOR_SNAPSHOT_META_PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(meta, fh, indent=2)
        fh.write("\n")
    logger.info("Snapshot saved to %s", cfg.REGRESSOR_SNAPSHOT_PATH)


def load_snapshot() -> pd.DataFrame:
    """Read the regressor price snapshot (one column per regressor key)."""
    if not cfg.REGRESSOR_SNAPSHOT_PATH.exists():
        raise FileNotFoundError(f"Snapshot not found: {cfg.REGRESSOR_SNAPSHOT_PATH}")
    frame = pd.read_csv(cfg.REGRESSOR_SNAPSHOT_PATH, index_col=cfg.DATE_COL)
    frame.index = pd.DatetimeIndex(pd.to_datetime(frame.index))
    frame.index.name = cfg.DATE_COL
    frame = frame.apply(pd.to_numeric, errors="coerce").sort_index()

    if set(frame.columns) != set(cfg.REGRESSOR_KEYS):
        raise ValueError(
            f"Snapshot columns {sorted(frame.columns)} do not match the configured "
            f"regressors {sorted(cfg.REGRESSOR_KEYS)}. Re-run with refresh_snapshot=True."
        )
    for spec in cfg.REGRESSORS:
        _check_price_series(frame[spec.key].dropna(), spec.label)
    return frame[list(cfg.REGRESSOR_KEYS)]


# --------------------------------------------------------------------------- #
# Transformations
# --------------------------------------------------------------------------- #
def _forward_fill_to_calendar(prices: pd.Series, calendar: pd.DatetimeIndex) -> pd.Series:
    """Last available price on or before each calendar date.

    Observations on dates outside the calendar (e.g. a day the EUA market was closed)
    are used for the fill, so the last known price is always the most recent one.
    """
    s = prices.dropna()
    filled = s.reindex(s.index.union(calendar)).ffill().reindex(calendar)
    if filled.isna().any():
        raise ValueError(
            f"{prices.name}: no price available before {filled.index[filled.isna()][0].date()}."
        )
    return filled


def _log_return_pct(prices: pd.Series) -> pd.Series:
    return cfg.RETURN_SCALE * np.log(prices).diff()


def _month_end_flag(prices: pd.Series, calendar: pd.DatetimeIndex) -> pd.Series:
    """1 on EUA-calendar days whose return window contains a month-end TTF trading day.

    A month-end day is the last observation of a calendar month in the series' own
    calendar. If that day is not an EUA trading day, the flag is placed on the next
    EUA day, because that is where the forward-filled return captures the move. The
    final (incomplete) month is skipped.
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
        prices = regressor_prices[spec.key].rename(spec.key)
        filled = _forward_fill_to_calendar(prices, calendar)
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
        Re-download the regressor prices and overwrite the snapshot in data/raw.
        If the snapshot does not exist it is downloaded automatically.
    write_processed_file : bool
        Also write the result to data/processed/.
    """
    eua_prices = load_eua_prices()

    if refresh_snapshot or not cfg.REGRESSOR_SNAPSHOT_PATH.exists():
        save_snapshot(download_regressor_prices())
    regressor_prices = load_snapshot()

    df = build_dataset(eua_prices, regressor_prices)
    validate_dataset(df)
    if write_processed_file:
        write_processed(df)
    return df


def split_dataset(
    df: pd.DataFrame, evaluation_size: int | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split into (estimation, evaluation) blocks, preserving time order.

    Default (evaluation_size=None): n_estimation = int(len(df) * ESTIMATION_SHARE).
    If `evaluation_size` is given (number of observations), the evaluation block is
    the last `evaluation_size` rows.
    """
    n = len(df)
    if evaluation_size is None:
        n_est = int(n * cfg.ESTIMATION_SHARE)
    else:
        if isinstance(evaluation_size, bool) or not isinstance(evaluation_size, (int, np.integer)):
            raise TypeError("evaluation_size must be an integer number of observations.")
        if not 1 <= evaluation_size < n:
            raise ValueError(
                f"evaluation_size must be between 1 and {n - 1} for a dataset of {n} rows; "
                f"got {evaluation_size}."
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
        help="re-download regressor prices and overwrite the snapshot in data/raw",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    df = load_data(refresh_snapshot=args.refresh_snapshot, write_processed_file=True)
    est, ev = split_dataset(df)
    print(f"Rows: {len(df)} ({df.index.min().date()} to {df.index.max().date()})")
    print(
        f"Default split: estimation {len(est)} "
        f"({est.index.min().date()} to {est.index.max().date()}), "
        f"evaluation {len(ev)} ({ev.index.min().date()} to {ev.index.max().date()})"
    )
    print(f"Columns: {', '.join(df.columns)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())