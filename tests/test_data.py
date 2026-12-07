"""Tests for forecastlab.data and forecastlab.config (Member 1).

Run from the repository root:
    python -m pytest tests/test_data.py -v
    python -m pytest tests/test_data.py -v -s    # also prints the TTF flag comparison

No test uses the network. Groups:
  1. Logic tests on small synthetic series (config dates are patched per test).
  2. Staleness, hardening, snapshot and refresh-safety tests (temporary directories).
  3. Validation and evaluation-window tests.
  4. Real-data tests on the committed raw file, snapshot and processed dataset.
     A few of these pin values observed in our own checks (see PINNED below). If a
     pinned value fails after a deliberate config or data change, update it and log
     the change in docs/decisions.md.
"""

import json
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from forecastlab import config as cfg  # noqa: E402
from forecastlab import data  # noqa: E402

# --------------------------------------------------------------------------- #
# PINNED values (from the notebook checks and the successful data.py runs)
# --------------------------------------------------------------------------- #
PINNED_ROWS = 2036
PINNED_FIRST_DATE = pd.Timestamp("2019-01-03")
PINNED_LAST_DATE = pd.Timestamp("2026-12-01")
PINNED_N_ESTIMATION = 1425
PINNED_N_EVALUATION = 611
PINNED_MAX_EVALUATION = 611
PINNED_CUTOFF = pd.Timestamp("2024-07-15")
PINNED_FIRST_EVALUATION_DATE = pd.Timestamp("2024-07-16")
PINNED_ROLL_DATE = pd.Timestamp("2019-10-01")  # day after the 2019-09-30 TTF jump
PINNED_ROLL_RETURN = 31.68                     # percent, TTF log return on 2019-09-30


# --------------------------------------------------------------------------- #
# Synthetic inputs
# --------------------------------------------------------------------------- #
def _walk(index: pd.DatetimeIndex, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, len(index)))), index=index)


def _make_inputs() -> tuple[pd.Series, pd.DataFrame]:
    calendar = pd.bdate_range("2020-01-01", "2020-03-31")
    eua = _walk(calendar, seed=1).rename("eua")
    reg_index = pd.bdate_range("2019-12-02", "2020-03-31")
    regressors = pd.DataFrame(
        {key: _walk(reg_index, seed=10 + i) for i, key in enumerate(cfg.REGRESSOR_KEYS)}
    )
    regressors.index.name = cfg.DATE_COL
    return eua, regressors


@pytest.fixture
def small(monkeypatch):
    """Small synthetic sample with config dates patched to match."""
    monkeypatch.setattr(cfg, "BASE_PRICE_DATE", date(2020, 1, 1))
    monkeypatch.setattr(cfg, "SAMPLE_START", date(2020, 1, 2))
    monkeypatch.setattr(cfg, "SAMPLE_END", date(2020, 3, 31))
    return _make_inputs()


@pytest.fixture
def small_df(small):
    eua, regressors = small
    return data.build_dataset(eua, regressors)


# --------------------------------------------------------------------------- #
# 1. Logic tests (synthetic)
# --------------------------------------------------------------------------- #
def test_log_return_formula(small, small_df):
    eua, _ = small
    expected = (100.0 * np.log(eua / eua.shift(1))).reindex(small_df.index)
    np.testing.assert_allclose(small_df[cfg.EUA_RET_COL], expected)


def test_squared_return(small_df):
    np.testing.assert_allclose(small_df[cfg.EUA_RET_SQ_COL], small_df[cfg.EUA_RET_COL] ** 2)


def test_lag_alignment(small, small_df):
    _, regressors = small
    for spec in cfg.REGRESSORS:
        ret = 100.0 * np.log(regressors[spec.key]).diff()
        expected = ret.shift(cfg.LAG).reindex(small_df.index)
        np.testing.assert_allclose(small_df[spec.lag_col], expected, err_msg=spec.key)


def test_no_look_ahead_in_regressors(small):
    eua, regressors = small
    t0 = pd.Timestamp("2020-02-14")
    base = data.build_dataset(eua, regressors)

    changed = regressors.copy()
    changed.loc[t0, "brent"] *= 1.5
    shocked = data.build_dataset(eua, changed)

    pd.testing.assert_frame_equal(base.loc[:t0], shocked.loc[:t0])
    nxt = base.index[base.index.get_loc(t0) + 1]
    assert not np.isclose(base.loc[nxt, "brent_ret_lag1"], shocked.loc[nxt, "brent_ret_lag1"])


def test_regressor_columns_independent_of_eua_prices(small):
    eua, regressors = small
    base = data.build_dataset(eua, regressors)
    eua2 = eua.copy()
    eua2.loc[pd.Timestamp("2020-02-14")] *= 1.5
    other = data.build_dataset(eua2, regressors)
    cols = [*cfg.REGRESSOR_LAG_COLS, cfg.TTF_MONTH_END_COL]
    pd.testing.assert_frame_equal(base[cols], other[cols])


def test_forward_fill_gives_zero_return_on_closed_day(small):
    eua, regressors = small
    cal = eua.index
    d, nxt, after = cal[30], cal[31], cal[32]
    original = regressors["stoxx50"].copy()
    regressors.loc[d, "stoxx50"] = np.nan

    df = data.build_dataset(eua, regressors)

    assert df.loc[nxt, "stoxx50_ret_lag1"] == 0.0
    two_day_move = 100.0 * np.log(original.loc[nxt] / original.loc[cal[29]])
    assert df.loc[after, "stoxx50_ret_lag1"] == pytest.approx(two_day_move)


def test_fill_uses_observations_from_non_eua_days(small):
    eua, regressors = small
    cal = eua.index
    a, d, e, f = cal[10], cal[11], cal[12], cal[13]
    original = regressors["vix"].copy()
    eua = eua.drop(d)                  # EUA closed on d, the VIX traded
    regressors.loc[e, "vix"] = np.nan  # VIX missing on e: last known price is from d

    df = data.build_dataset(eua, regressors)

    expected = 100.0 * np.log(original.loc[d] / original.loc[a])
    assert df.loc[f, "vix_ret_lag1"] == pytest.approx(expected)


def test_missing_early_price_raises(small):
    eua, regressors = small
    regressors.loc[:"2020-01-14", "brent"] = np.nan
    with pytest.raises(ValueError, match="no price available"):
        data.build_dataset(eua, regressors)


def test_month_end_flag_on_matching_day(small):
    eua, regressors = small
    ttf = regressors["ttf"].loc["2020-01-02":]
    flag = data._month_end_flag(ttf, eua.index)
    assert list(flag.index[flag == 1]) == [pd.Timestamp("2020-01-31"), pd.Timestamp("2020-02-28")]


def test_month_end_flag_moves_to_next_eua_day_when_eua_closed(small):
    eua, regressors = small
    ttf = regressors["ttf"].loc["2020-01-02":]
    calendar = eua.index.drop(pd.Timestamp("2020-01-31"))
    flag = data._month_end_flag(ttf, calendar)
    assert list(flag.index[flag == 1]) == [pd.Timestamp("2020-02-03"), pd.Timestamp("2020-02-28")]


def test_month_end_flag_skips_incomplete_final_month(small):
    eua, regressors = small
    ttf = regressors["ttf"].loc["2020-01-02":]
    flag = data._month_end_flag(ttf, eua.index)
    assert flag.loc["2020-03-31"] == 0
    assert flag.sum() == 2


def test_month_end_flag_is_lagged_in_dataset(small_df):
    flagged = list(small_df.index[small_df[cfg.TTF_MONTH_END_COL] == 1])
    assert flagged == [pd.Timestamp("2020-02-03"), pd.Timestamp("2020-03-02")]
    assert small_df[cfg.TTF_MONTH_END_COL].dtype == np.int8


def test_unexpected_gap_raises_row_count_error(small):
    eua, regressors = small
    eua.iloc[30] = np.nan
    with pytest.raises(ValueError, match="Unexpected row count"):
        data.build_dataset(eua, regressors)


def test_sample_bounds_are_respected(small, monkeypatch):
    monkeypatch.setattr(cfg, "SAMPLE_END", date(2020, 3, 20))
    eua, regressors = small
    df = data.build_dataset(eua, regressors)
    assert df.index.min() == pd.Timestamp("2020-01-03")
    assert df.index.max() == pd.Timestamp("2020-03-20")
    data.validate_dataset(df)


def test_row_count_is_sample_dates_minus_lag(small, small_df):
    eua, _ = small
    in_sample = (eua.index >= pd.Timestamp(cfg.SAMPLE_START)) & (eua.index <= pd.Timestamp(cfg.SAMPLE_END))
    assert len(small_df) == in_sample.sum() - cfg.LAG


# --------------------------------------------------------------------------- #
# 2a. Staleness limit
# --------------------------------------------------------------------------- #
def test_staleness_of_exactly_seven_days_is_accepted(small):
    eua, regressors = small
    assert cfg.MAX_STALENESS_DAYS == 7
    # last real Brent price on Mon 2020-02-03; next one on Tue 2020-02-11 (age 7 on 02-10)
    regressors.loc["2020-02-04":"2020-02-10", "brent"] = np.nan
    df = data.build_dataset(eua, regressors)
    assert len(df) > 0 and not df.isna().any().any()


def test_staleness_of_eight_days_is_rejected(small):
    eua, regressors = small
    # next Brent price only on Wed 2020-02-12 (age 8 on 2020-02-11)
    regressors.loc["2020-02-04":"2020-02-11", "brent"] = np.nan
    with pytest.raises(ValueError, match="calendar days old"):
        data.build_dataset(eua, regressors)


def test_series_ending_too_early_is_rejected(small):
    eua, regressors = small
    regressors.loc["2020-03-02":, "vix"] = np.nan
    with pytest.raises(ValueError, match="calendar days old"):
        data.build_dataset(eua, regressors)


# --------------------------------------------------------------------------- #
# 2b. Raw-data hardening (parsing is strict before anything is dropped)
# --------------------------------------------------------------------------- #
def _write_eua(tmp_path: Path, monkeypatch, rows: list[tuple[str, str]]) -> None:
    path = tmp_path / "eua.csv"
    pd.DataFrame(rows, columns=[cfg.EUA_DATE_COLUMN, cfg.EUA_PRICE_COLUMN]).to_csv(path, index=False)
    monkeypatch.setattr(cfg, "EUA_RAW_PATH", path)


EUA_BAD_CASES = [
    ("blank price", [("12/31/2018", "80.0"), ("01/02/2019", "")], "missing values"),
    ("duplicate date", [("12/31/2018", "80.0"), ("12/31/2018", "81.0")], "duplicate dates"),
    ("infinite price", [("12/31/2018", "80.0"), ("01/02/2019", "inf")], "infinite"),
    ("unparseable price", [("12/31/2018", "80.0"), ("01/02/2019", "abc")], "unparseable"),
    ("wrong first date", [("01/02/2019", "80.0"), ("01/03/2019", "81.0")], "base date"),
    ("empty file", [], "empty"),
]


@pytest.mark.parametrize("name, rows, message", EUA_BAD_CASES, ids=[c[0] for c in EUA_BAD_CASES])
def test_bad_raw_eua_file_is_rejected(tmp_path, monkeypatch, name, rows, message):
    _write_eua(tmp_path, monkeypatch, rows)
    with pytest.raises(ValueError, match=message):
        data.load_eua_prices()


def test_clean_series_rejects_infinite_values():
    s = pd.Series([1.0, np.inf], index=pd.to_datetime(["2020-01-01", "2020-01-02"]))
    with pytest.raises(ValueError, match="infinite"):
        data._clean_series(s, "x", allow_missing=True)


def test_clean_series_rejects_duplicate_dates():
    s = pd.Series([1.0, 2.0], index=pd.to_datetime(["2020-01-01", "2020-01-01"]))
    with pytest.raises(ValueError, match="duplicate dates"):
        data._clean_series(s, "x", allow_missing=True)


def test_clean_series_rejects_unparseable_text():
    s = pd.Series(["1.5", "n/a"], index=pd.to_datetime(["2020-01-01", "2020-01-02"]))
    with pytest.raises(ValueError, match="unparseable"):
        data._clean_series(s, "x", allow_missing=True, missing_markers=(".",))


def test_clean_series_accepts_fred_missing_marker():
    s = pd.Series(["1.5", ".", "2.0"], index=pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03"]))
    out = data._clean_series(s, "x", allow_missing=True, missing_markers=(".",))
    assert list(out) == [1.5, 2.0]


# --------------------------------------------------------------------------- #
# 2c. Snapshot: loading, metadata, refresh safety (temporary directory, no network)
# --------------------------------------------------------------------------- #
@pytest.fixture
def snap_env(small, tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    monkeypatch.setattr(cfg, "RAW_DIR", raw)
    monkeypatch.setattr(cfg, "REGRESSOR_SNAPSHOT_PATH", raw / "regressors_snapshot.csv")
    monkeypatch.setattr(cfg, "REGRESSOR_SNAPSHOT_META_PATH", raw / "regressors_snapshot_meta.json")
    eua, regressors = small
    monkeypatch.setattr(data, "load_eua_prices", lambda: eua)
    return eua, regressors


def _snapshot_bytes() -> tuple[bytes, bytes]:
    return cfg.REGRESSOR_SNAPSHOT_PATH.read_bytes(), cfg.REGRESSOR_SNAPSHOT_META_PATH.read_bytes()


def _edit_meta(mutate) -> None:
    path = cfg.REGRESSOR_SNAPSHOT_META_PATH
    meta = json.loads(path.read_text(encoding="utf-8"))
    mutate(meta)
    path.write_text(json.dumps(meta), encoding="utf-8")


def _corrupt_cell(value: str) -> None:
    path = cfg.REGRESSOR_SNAPSHOT_PATH
    lines = path.read_text(encoding="utf-8").splitlines()
    parts = lines[10].split(",")
    parts[1] = value
    lines[10] = ",".join(parts)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_snapshot_round_trip(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    loaded = data.load_snapshot()
    pd.testing.assert_frame_equal(loaded, regressors, check_freq=False)
    assert not list(cfg.RAW_DIR.glob("*.tmp"))


def test_missing_snapshot_raises_file_not_found(snap_env, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(data, "download_regressor_prices", forbidden)
    with pytest.raises(FileNotFoundError, match="refresh-snapshot"):
        data.load_snapshot()
    with pytest.raises(FileNotFoundError, match="refresh-snapshot"):
        data.load_data()


def test_missing_metadata_raises_file_not_found(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    cfg.REGRESSOR_SNAPSHOT_META_PATH.unlink()
    with pytest.raises(FileNotFoundError, match="metadata"):
        data.load_snapshot()


def test_invalid_metadata_json_is_rejected(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    cfg.REGRESSOR_SNAPSHOT_META_PATH.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        data.load_snapshot()


METADATA_MISMATCHES = [
    ("observation count", lambda m: m["series"]["brent"].__setitem__("n_observations", 1)),
    ("identifier", lambda m: m["series"]["vix"].__setitem__("identifier", "OTHER")),
    ("first date", lambda m: m["series"]["ttf"].__setitem__("first_observation", "2000-01-01")),
    ("last date", lambda m: m["series"]["stoxx50"].__setitem__("last_observation", "2000-01-01")),
    ("missing series", lambda m: m["series"].pop("brent")),
    ("bad download date", lambda m: m.__setitem__("download_date_utc", "yesterday")),
]


@pytest.mark.parametrize("name, mutate", METADATA_MISMATCHES, ids=[c[0] for c in METADATA_MISMATCHES])
def test_metadata_mismatch_is_rejected(snap_env, name, mutate):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    _edit_meta(mutate)
    with pytest.raises(ValueError, match="metadata does not match"):
        data.load_snapshot()


def test_duplicate_snapshot_dates_are_rejected(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    path = cfg.REGRESSOR_SNAPSHOT_PATH
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([*lines, lines[10]]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate dates"):
        data.load_snapshot()


def test_infinite_snapshot_price_is_rejected(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    _corrupt_cell("inf")
    with pytest.raises(ValueError, match="infinite"):
        data.load_snapshot()


def test_unparseable_snapshot_price_is_rejected(snap_env):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    _corrupt_cell("abc")
    with pytest.raises(ValueError, match="unparseable"):
        data.load_snapshot()


def test_snapshot_with_wrong_columns_is_rejected(tmp_path, monkeypatch):
    bad = tmp_path / "bad_snapshot.csv"
    pd.DataFrame({cfg.DATE_COL: ["2019-01-01"], "foo": [1.0]}).to_csv(bad, index=False)
    monkeypatch.setattr(cfg, "REGRESSOR_SNAPSHOT_PATH", bad)
    with pytest.raises(ValueError, match="do not match"):
        data.load_snapshot()


def test_failed_download_keeps_existing_snapshot(snap_env, monkeypatch):
    eua, regressors = snap_env
    data.save_snapshot(regressors)
    before = _snapshot_bytes()

    def fail():
        raise RuntimeError("network down")

    monkeypatch.setattr(data, "download_regressor_prices", fail)
    with pytest.raises(RuntimeError, match="network down"):
        data.download_and_save_snapshot(eua)
    with pytest.raises(RuntimeError, match="network down"):
        data.load_data(refresh_snapshot=True)
    assert _snapshot_bytes() == before


def test_invalid_downloaded_data_keeps_existing_snapshot(snap_env, monkeypatch):
    eua, regressors = snap_env
    data.save_snapshot(regressors)
    before = _snapshot_bytes()

    stale = regressors.copy()
    stale.loc["2020-03-02":, "vix"] = np.nan  # series ends a month early
    monkeypatch.setattr(data, "download_regressor_prices", lambda: stale)

    with pytest.raises(ValueError, match="calendar days old"):
        data.download_and_save_snapshot(eua)
    with pytest.raises(ValueError, match="calendar days old"):
        data.load_data(refresh_snapshot=True)
    assert _snapshot_bytes() == before
    assert not list(cfg.RAW_DIR.glob("*.tmp"))


def test_successful_refresh_replaces_snapshot(snap_env, monkeypatch):
    eua, regressors = snap_env
    data.save_snapshot(regressors)
    new = regressors * 1.01
    monkeypatch.setattr(data, "download_regressor_prices", lambda: new)

    df = data.load_data(refresh_snapshot=True)

    pd.testing.assert_frame_equal(data.load_snapshot(), new, check_freq=False)
    assert len(df) > 0
    assert not list(cfg.RAW_DIR.glob("*.tmp"))


def test_failed_write_leaves_existing_snapshot_and_no_temp_files(snap_env, monkeypatch):
    _, regressors = snap_env
    data.save_snapshot(regressors)
    before = _snapshot_bytes()

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(data.json, "dump", boom)
    with pytest.raises(OSError, match="disk full"):
        data.save_snapshot(regressors * 1.5)

    assert _snapshot_bytes() == before
    assert not list(cfg.RAW_DIR.glob("*.tmp"))


# --------------------------------------------------------------------------- #
# 3a. Dataset validation
# --------------------------------------------------------------------------- #
def test_valid_dataset_passes_validation(small_df):
    data.validate_dataset(small_df)


def _set_nan(d):
    d = d.copy()
    d.iloc[3, 0] = np.nan
    return d


def _set_inf(d):
    d = d.copy()
    d.iloc[3, 2] = np.inf
    return d


def _bad_square(d):
    d = d.copy()
    d[cfg.EUA_RET_SQ_COL] = d[cfg.EUA_RET_SQ_COL] * 1.1
    return d


def _bad_flag(d):
    d = d.copy()
    d[cfg.TTF_MONTH_END_COL] = 2
    return d


def _shift_dates(d):
    d = d.copy()
    d.index = d.index + pd.Timedelta(days=400)
    return d


INVALID_CASES = [
    ("empty dataset", lambda d: d.iloc[0:0], "empty"),
    ("wrong column order", lambda d: d[list(reversed(d.columns))], "columns"),
    ("nan", _set_nan, "missing values"),
    ("inf", _set_inf, "non-finite"),
    ("duplicate date", lambda d: pd.concat([d, d.iloc[[0]]]), "strictly increasing"),
    ("unsorted", lambda d: d.iloc[::-1], "strictly increasing"),
    ("out of range", _shift_dates, "outside"),
    ("wrong square", _bad_square, "not the square"),
    ("bad flag", _bad_flag, "0/1"),
    ("not datetime index", lambda d: d.reset_index(drop=True), "DatetimeIndex"),
    ("wrong index name", lambda d: d.rename_axis("x"), "index name"),
]


@pytest.mark.parametrize("name, mutate, message", INVALID_CASES, ids=[c[0] for c in INVALID_CASES])
def test_invalid_dataset_is_rejected(small_df, name, mutate, message):
    with pytest.raises(ValueError, match=message):
        data.validate_dataset(mutate(small_df))


# --------------------------------------------------------------------------- #
# 3b. Splits and evaluation-window bounds
# --------------------------------------------------------------------------- #
def _frame(n: int) -> pd.DataFrame:
    return pd.DataFrame({"a": np.arange(n)}, index=pd.bdate_range("2019-01-03", periods=n))


@pytest.fixture
def eval_frame(monkeypatch):
    """2,036-row frame whose model-selection cutoff leaves exactly 611 rows after it."""
    df = _frame(PINNED_ROWS)
    monkeypatch.setattr(cfg, "MODEL_SELECTION_CUTOFF", df.index[PINNED_N_ESTIMATION - 1].date())
    return df


def test_default_split_sizes_and_contiguity():
    df = _frame(PINNED_ROWS)
    est, ev = data.split_dataset(df)
    assert (len(est), len(ev)) == (PINNED_N_ESTIMATION, PINNED_N_EVALUATION)
    assert est.index.max() < ev.index.min()
    pd.testing.assert_frame_equal(pd.concat([est, ev]), df)


@pytest.mark.parametrize("n, expected", [(7, 4), (11, 7), (99, 69), (101, 70), (2036, 1425)])
def test_estimation_size_uses_floor(n, expected):
    est, ev = data.split_dataset(_frame(n))
    assert len(est) == expected
    assert len(est) + len(ev) == n


def test_max_evaluation_size_is_rows_after_cutoff(eval_frame):
    assert data.max_evaluation_size(eval_frame) == PINNED_MAX_EVALUATION


@pytest.mark.parametrize("size", [250, 300, 611])
def test_evaluation_size_within_bounds_is_accepted(eval_frame, size):
    est, ev = data.split_dataset(eval_frame, evaluation_size=size)
    assert len(ev) == size
    assert len(est) == len(eval_frame) - size
    assert list(ev.index) == list(eval_frame.index[-size:])


def test_largest_evaluation_window_starts_right_after_cutoff(eval_frame):
    est, ev = data.split_dataset(eval_frame, evaluation_size=611)
    assert est.index.max() == pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF)


def test_numpy_integer_evaluation_size_is_accepted(eval_frame):
    est, ev = data.split_dataset(eval_frame, evaluation_size=np.int64(300))
    assert len(ev) == 300


@pytest.mark.parametrize("size", [249, 612, 0, -5, 5000])
def test_evaluation_size_outside_bounds_is_rejected(eval_frame, size):
    with pytest.raises(ValueError, match="must be between"):
        data.split_dataset(eval_frame, evaluation_size=size)


@pytest.mark.parametrize("bad", [1.5, 250.0, "300", True])
def test_invalid_evaluation_size_type_raises(eval_frame, bad):
    with pytest.raises(TypeError):
        data.split_dataset(eval_frame, evaluation_size=bad)


def test_cutoff_too_late_for_minimum_window_raises(monkeypatch):
    df = _frame(PINNED_ROWS)
    monkeypatch.setattr(cfg, "MODEL_SELECTION_CUTOFF", df.index[-100].date())
    with pytest.raises(ValueError, match="rows lie after"):
        data.split_dataset(df, evaluation_size=250)


# --------------------------------------------------------------------------- #
# 4. Real-data tests (committed files, no network)
# --------------------------------------------------------------------------- #
def _require(path: Path) -> None:
    if not path.exists():
        pytest.fail(
            f"Missing {path}. Build it first with: python -m forecastlab.data --refresh-snapshot"
        )


@pytest.fixture(scope="module")
def real_df() -> pd.DataFrame:
    _require(cfg.EUA_RAW_PATH)
    _require(cfg.REGRESSOR_SNAPSHOT_PATH)
    _require(cfg.REGRESSOR_SNAPSHOT_META_PATH)
    return data.load_data()


def _raw_eua() -> pd.DataFrame:
    raw = pd.read_csv(cfg.EUA_RAW_PATH, dtype=str)
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(raw[cfg.EUA_DATE_COLUMN], format=cfg.EUA_DATE_FORMAT),
            "price": pd.to_numeric(raw[cfg.EUA_PRICE_COLUMN].str.replace(",", "", regex=False)),
            "chg": pd.to_numeric(raw["Change %"].str.replace("%", "", regex=False)),
        }
    )
    return out.sort_values("date").reset_index(drop=True)


def test_eua_file_integrity():
    _require(cfg.EUA_RAW_PATH)
    eua = data.load_eua_prices()
    assert eua.index.min() == pd.Timestamp(cfg.BASE_PRICE_DATE)
    assert eua.index.max() == pd.Timestamp(cfg.SAMPLE_END)
    assert eua.index.is_unique and eua.index.is_monotonic_increasing
    assert (eua > 0).all()

    raw = _raw_eua()
    simple = 100.0 * raw["price"].pct_change()
    assert (simple - raw["chg"]).abs().iloc[1:].max() < 0.02


def test_dataset_shape_and_columns(real_df):
    assert len(real_df) == PINNED_ROWS
    assert real_df.index.min() == PINNED_FIRST_DATE
    assert real_df.index.max() == PINNED_LAST_DATE
    assert list(real_df.columns) == list(cfg.MODEL_COLUMNS)
    assert not real_df.isna().any().any()


def test_dataset_dates_match_eua_calendar(real_df):
    eua = data.load_eua_prices()
    expected = eua.index[(eua.index >= PINNED_FIRST_DATE) & (eua.index <= PINNED_LAST_DATE)]
    assert list(real_df.index) == list(expected)


def test_eua_returns_match_independent_recomputation(real_df):
    raw = _raw_eua().set_index("date")["price"]
    expected = (100.0 * np.log(raw / raw.shift(1))).reindex(real_df.index)
    np.testing.assert_allclose(real_df[cfg.EUA_RET_COL], expected)


def test_processed_file_is_current(real_df):
    _require(cfg.PROCESSED_PATH)
    disk = pd.read_csv(cfg.PROCESSED_PATH, index_col=cfg.DATE_COL)
    disk.index = pd.DatetimeIndex(pd.to_datetime(disk.index), name=cfg.DATE_COL)
    pd.testing.assert_frame_equal(disk, real_df, check_dtype=False, check_freq=False, rtol=1e-9)


def test_loading_twice_gives_identical_data(real_df):
    pd.testing.assert_frame_equal(real_df, data.load_data())


def test_load_data_makes_no_network_calls(real_df, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(data, "download_regressor_prices", forbidden)
    monkeypatch.setattr(data, "_download_fred", forbidden)
    monkeypatch.setattr(data, "_download_yahoo", forbidden)
    pd.testing.assert_frame_equal(data.load_data(), real_df)


def test_default_split_on_real_data(real_df):
    est, ev = data.split_dataset(real_df)
    assert (len(est), len(ev)) == (PINNED_N_ESTIMATION, PINNED_N_EVALUATION)
    assert est.index.max() == PINNED_CUTOFF
    assert ev.index.min() == PINNED_FIRST_EVALUATION_DATE


def test_default_estimation_end_equals_model_selection_cutoff(real_df):
    est, _ = data.split_dataset(real_df)
    assert est.index.max() == pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF) == PINNED_CUTOFF


def test_max_evaluation_size_on_real_data(real_df):
    assert data.max_evaluation_size(real_df) == PINNED_MAX_EVALUATION
    for size in (cfg.MIN_VALID_FORECASTS, PINNED_MAX_EVALUATION):
        est, ev = data.split_dataset(real_df, evaluation_size=size)
        assert len(ev) == size
    for size in (cfg.MIN_VALID_FORECASTS - 1, PINNED_MAX_EVALUATION + 1):
        with pytest.raises(ValueError):
            data.split_dataset(real_df, evaluation_size=size)


def test_known_ttf_rollover_indicator_case(real_df):
    assert real_df.loc[PINNED_ROLL_DATE, cfg.TTF_MONTH_END_COL] == 1
    assert real_df.loc[PINNED_ROLL_DATE, "ttf_ret_lag1"] == pytest.approx(PINNED_ROLL_RETURN, abs=0.05)


def test_refined_flag_rule_covers_exact_matches():
    _require(cfg.REGRESSOR_SNAPSHOT_PATH)
    _require(cfg.EUA_RAW_PATH)
    ttf = data.load_snapshot()["ttf"].dropna()
    calendar = data.load_eua_prices().index

    flag = data._month_end_flag(ttf, calendar)
    refined = set(flag.index[flag == 1])

    obs = ttf.index
    last_in_month = (
        pd.Series(obs, index=obs).groupby(obs.to_period("M")).max().sort_index().iloc[:-1]
    )
    exact = set(last_in_month[last_in_month.isin(calendar)])

    assert exact <= refined
    assert len(refined) == len(last_in_month)
    print(
        f"\nTTF month-end flags: {len(refined)} (refined rule), {len(exact)} exact EUA-date "
        f"matches, {len(refined - exact)} flags moved to the next EUA trading day."
    )


# --------------------------------------------------------------------------- #
# Snapshot (committed files) and config tests
# --------------------------------------------------------------------------- #
def test_snapshot_structure():
    _require(cfg.REGRESSOR_SNAPSHOT_PATH)
    _require(cfg.REGRESSOR_SNAPSHOT_META_PATH)
    snap = data.load_snapshot()
    assert list(snap.columns) == list(cfg.REGRESSOR_KEYS)
    for key in cfg.REGRESSOR_KEYS:
        s = snap[key].dropna()
        assert s.index.min() <= pd.Timestamp(cfg.BASE_PRICE_DATE)
        assert s.index.max() >= pd.Timestamp(cfg.SAMPLE_END) - pd.Timedelta(days=cfg.MAX_STALENESS_DAYS)
        assert s.index.max() <= pd.Timestamp(cfg.SAMPLE_END)
        assert (s > 0).all()


def test_snapshot_metadata_matches_snapshot():
    _require(cfg.REGRESSOR_SNAPSHOT_PATH)
    _require(cfg.REGRESSOR_SNAPSHOT_META_PATH)
    meta = json.loads(cfg.REGRESSOR_SNAPSHOT_META_PATH.read_text(encoding="utf-8"))
    snap = data.load_snapshot()

    datetime.fromisoformat(meta["download_date_utc"])
    assert set(meta["series"]) == set(cfg.REGRESSOR_KEYS)
    for spec in cfg.REGRESSORS:
        info = meta["series"][spec.key]
        s = snap[spec.key].dropna()
        assert info["source"] == spec.source
        assert info["identifier"] == spec.identifier
        assert info["n_observations"] == len(s)
        assert info["first_observation"] == s.index.min().date().isoformat()
        assert info["last_observation"] == s.index.max().date().isoformat()


def test_config_consistency():
    assert len(set(cfg.MODEL_COLUMNS)) == len(cfg.MODEL_COLUMNS)
    assert len(cfg.MODEL_COLUMNS) == 2 + len(cfg.REGRESSORS) + 1
    for spec in cfg.REGRESSORS:
        assert spec.lag_col == f"{spec.key}_ret_lag{cfg.LAG}"
        assert f"{spec.key}_ret" not in cfg.MODEL_COLUMNS  # no same-day regressor returns
    assert cfg.TTF_MONTH_END_COL.startswith(cfg.ROLL_FLAG_KEY)
    assert cfg.PROJECT_ROOT.is_absolute()
    assert cfg.EUA_RAW_PATH.parent == cfg.RAW_DIR


def test_agreed_rule_constants():
    assert cfg.MAX_STALENESS_DAYS == 7
    assert cfg.MIN_VALID_FORECASTS == 250
    assert cfg.ESTIMATION_SHARE == 0.70
    assert cfg.MODEL_SELECTION_CUTOFF == PINNED_CUTOFF.date()
    assert cfg.SAMPLE_START < cfg.MODEL_SELECTION_CUTOFF < cfg.SAMPLE_END