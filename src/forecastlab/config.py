"""Shared settings for the EUA forecasting project (single source of truth).

Everything that more than one module needs to agree on lives here: sample dates,
the estimation/evaluation split, data sources, file paths and the column names of
the processed dataset. No other module should hard-code these values.

Owner: Member 1 (data). Other members import from this module and must not
redefine any of these values.

Conventions encoded here (see docs/conventions.md and docs/decisions.md):
- Target: EUA futures closing price, converted to log returns in percent.
- Returns: r_t = 100 * ln(P_t / P_{t-1}).
- Regressors enter the models only through their lag-1 return (LAG = 1).
- Sample: 2019-01-02 (first return) to 2026-12-01 (common end date, set by the
  Brent series, which is the series that ends earliest). The first return row is
  lost to the lag, so the modelling dataset starts on 2019-01-03.
- Default split: first 70% of the modelling rows for estimation, rest for
  evaluation, n_estimation = int(n * ESTIMATION_SHARE) (floor).
- Model-selection cutoff: model specifications (orders, regressors, windows) are
  chosen using data up to MODEL_SELECTION_CUTOFF only. Changing the evaluation
  window never changes them. Observations after the cutoff may be used for rolling
  or expanding re-estimation, but never for retrospective model selection.
- Evaluation window bounds enforced by the data layer: MIN_VALID_FORECASTS rows at
  least, and at most the number of rows after MODEL_SELECTION_CUTOFF. Horizon-
  specific validation (e.g. at least MIN_VALID_FORECASTS valid forecast-actual
  pairs after convergence failures) belongs to the forecasting engine (Member 3).
"""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths (resolved from this file: <root>/src/forecastlab/config.py)
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

EUA_RAW_PATH = RAW_DIR / "eua_yearly_futures.csv"  # untouched Investing.com export
REGRESSOR_SNAPSHOT_PATH = RAW_DIR / "regressors_snapshot.csv"  # dated raw download
REGRESSOR_SNAPSHOT_META_PATH = RAW_DIR / "regressors_snapshot_meta.json"
PROCESSED_PATH = PROCESSED_DIR / "eua_model_dataset.csv"

# --------------------------------------------------------------------------- #
# Sample definition
# --------------------------------------------------------------------------- #
# Last price needed to compute the first return. The raw EUA file starts here.
BASE_PRICE_DATE = date(2018, 12, 31)
# First date on which a return is observed (first trading day after the base date
# is 2019-01-02; this is the lower bound used to filter returns).
SAMPLE_START = date(2019, 1, 1)
# Common end date: Brent (FRED) is the series that ends earliest. Hard-coded on
# purpose so results do not change when data providers publish new observations.
SAMPLE_END = date(2026, 12, 1)

# Regressor downloads start earlier than the sample so that prices exist before
# the first EUA date for forward-filling and for the first lagged return.
DOWNLOAD_START = date(2018, 12, 1)
DOWNLOAD_END = SAMPLE_END                          # inclusive (FRED)
DOWNLOAD_END_EXCLUSIVE = SAMPLE_END + timedelta(days=1)  # exclusive (yfinance)

# --------------------------------------------------------------------------- #
# Returns and lags
# --------------------------------------------------------------------------- #
RETURN_SCALE = 100.0  # returns are expressed in percent
LAG = 1               # regressors enter models only as lag-1 returns

# --------------------------------------------------------------------------- #
# Data-quality rule: maximum staleness of a forward-filled regressor price
# --------------------------------------------------------------------------- #
# A regressor price may be carried forward for at most this many calendar days since
# its last real observation. Exactly MAX_STALENESS_DAYS is allowed; more raises an error.
MAX_STALENESS_DAYS = 7

# --------------------------------------------------------------------------- #
# Estimation / evaluation split (agreed by the group)
# --------------------------------------------------------------------------- #
# Default split rule. The application lets the user change the evaluation window, so
# the processed file deliberately contains no split indicator.
# n_estimation = int(n_rows * ESTIMATION_SHARE), where n_rows is the number of rows of
# the modelling dataset (after the lag row has been dropped).
ESTIMATION_SHARE = 0.70

# Last date of the default estimation window: model selection uses data up to and
# including this date only. Fixed (not derived from ESTIMATION_SHARE) so that it does
# not move if the evaluation window is changed or the data are extended.
MODEL_SELECTION_CUTOFF = date(2024, 7, 15)

# Minimum number of evaluation rows accepted by the data layer. This is the spec's
# minimum number of daily out-of-sample forecasts. The forecasting engine must also
# check the number of valid forecast-actual pairs at each horizon.
MIN_VALID_FORECASTS = 250

# The maximum evaluation size is NOT a constant: it is the number of dataset rows
# after MODEL_SELECTION_CUTOFF, computed by forecastlab.data.max_evaluation_size().

# --------------------------------------------------------------------------- #
# Raw EUA file format (Investing.com export)
# --------------------------------------------------------------------------- #
EUA_DATE_COLUMN = "Date"
EUA_PRICE_COLUMN = "Price"  # closing price
EUA_DATE_FORMAT = "%m/%d/%Y"

# --------------------------------------------------------------------------- #
# Regressors
# --------------------------------------------------------------------------- #
SOURCE_FRED = "fred"
SOURCE_YAHOO = "yahoo"

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
YAHOO_AUTO_ADJUST = False
YAHOO_PRICE_FIELD = "Close"


@dataclass(frozen=True, slots=True)
class RegressorSpec:
    """One explanatory variable and where its raw prices come from."""

    key: str          # short name used in snapshot and processed columns
    label: str        # human-readable name for tables, plots and the app
    source: str       # SOURCE_FRED or SOURCE_YAHOO
    identifier: str   # FRED series id or Yahoo ticker
    description: str  # one-line description for the data dictionary

    @property
    def lag_col(self) -> str:
        """Name of the lagged-return column in the processed dataset."""
        return f"{self.key}_ret_lag{LAG}"


REGRESSORS: tuple[RegressorSpec, ...] = (
    RegressorSpec(
        key="brent",
        label="Brent crude oil",
        source=SOURCE_FRED,
        identifier="DCOILBRENTEU",
        description="Brent crude oil spot price, Europe (EIA via FRED), daily.",
    ),
    RegressorSpec(
        key="vix",
        label="VIX",
        source=SOURCE_FRED,
        identifier="VIXCLS",
        description="CBOE Volatility Index, daily close (FRED).",
    ),
    RegressorSpec(
        key="ttf",
        label="TTF natural gas",
        source=SOURCE_YAHOO,
        identifier="TTF=F",
        description="Dutch TTF natural gas futures, Yahoo Finance continuous series.",
    ),
    RegressorSpec(
        key="stoxx50",
        label="Euro STOXX 50",
        source=SOURCE_YAHOO,
        identifier="^STOXX50E",
        description="Euro STOXX 50 index level, Yahoo Finance, daily close.",
    ),
)

REGRESSOR_KEYS: tuple[str, ...] = tuple(r.key for r in REGRESSORS)

# The TTF continuous series shows larger returns on the last observed trading day of
# each month. The flag marks that day as a POTENTIAL contract-rollover indicator; it is
# not a verified rollover flag. The raw series is kept unaltered, and the flag does not
# correct the TTF return itself.
ROLL_FLAG_KEY = "ttf"

# --------------------------------------------------------------------------- #
# Processed dataset (data/processed/eua_model_dataset.csv)
# --------------------------------------------------------------------------- #
DATE_COL = "date"
EUA_RET_COL = "eua_ret"        # 100 * ln(P_t / P_{t-1}), percent
EUA_RET_SQ_COL = "eua_ret_sq"  # squared return (percent^2), realised-variance proxy
REGRESSOR_LAG_COLS: tuple[str, ...] = tuple(r.lag_col for r in REGRESSORS)
# 1 if the lagged TTF observation date was the last observed trading day of its month
TTF_MONTH_END_COL = f"{ROLL_FLAG_KEY}_month_end_lag{LAG}"

MODEL_COLUMNS: tuple[str, ...] = (
    EUA_RET_COL,
    EUA_RET_SQ_COL,
    *REGRESSOR_LAG_COLS,
    TTF_MONTH_END_COL,
)

# --------------------------------------------------------------------------- #
# Import-time sanity checks (fail early on inconsistent settings)
# --------------------------------------------------------------------------- #
assert BASE_PRICE_DATE < SAMPLE_START < SAMPLE_END, "sample dates out of order"
assert SAMPLE_START < MODEL_SELECTION_CUTOFF < SAMPLE_END, "cutoff must lie inside the sample"
assert DOWNLOAD_START <= BASE_PRICE_DATE, "downloads must start before the base price date"
assert 0.0 < ESTIMATION_SHARE < 1.0, "ESTIMATION_SHARE must be strictly between 0 and 1"
assert LAG >= 1, "regressors must be lagged by at least one day"
assert MAX_STALENESS_DAYS >= 1, "MAX_STALENESS_DAYS must be at least 1"
assert MIN_VALID_FORECASTS >= 1, "MIN_VALID_FORECASTS must be at least 1"
assert len(set(REGRESSOR_KEYS)) == len(REGRESSOR_KEYS), "duplicate regressor keys"
assert ROLL_FLAG_KEY in REGRESSOR_KEYS, "ROLL_FLAG_KEY must be a configured regressor"
assert all(r.source in (SOURCE_FRED, SOURCE_YAHOO) for r in REGRESSORS), "unknown source"