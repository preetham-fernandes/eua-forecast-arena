# Data dictionary

Last updated: 2026-12-07. Owner: Member 1. All values below are produced by
`forecastlab.data.load_data()`; the column names are defined in `config.MODEL_COLUMNS`.
Conventions behind these definitions are in `docs/conventions.md`.

## 1. Processed dataset

File: `data/processed/eua_model_dataset.csv` (UTF-8, comma-separated, LF line endings).
Rows: 2,036, one per EUA trading day from 2019-01-03 to 2026-12-01. Index: `date`.
No missing values. Load it with `from forecastlab.data import load_data`.

| Column | Type | Unit | Role | Definition |
|---|---|---|---|---|
| `date` (index) | datetime | ISO date | Index | EUA trading day t to which the row refers. Format `YYYY-MM-DD`. |
| `eua_ret` | float64 | percent | Target | EUA log return on day t: `100 * ln(P_t / P_{t-1})`, where P is the EUA closing price and t-1 is the previous EUA trading day. |
| `eua_ret_sq` | float64 | percent squared | Variance proxy | `eua_ret ** 2`. Used to evaluate variance forecasts. Not a predictor. |
| `brent_ret_lag1` | float64 | percent | Regressor | Log return of the Brent spot price on the previous EUA trading day: `100 * ln(B_{t-1} / B_{t-2})`, where B is the forward-filled Brent price on the EUA calendar. |
| `vix_ret_lag1` | float64 | percent | Regressor | Log change of the VIX index level on the previous EUA trading day, same construction. |
| `ttf_ret_lag1` | float64 | percent | Regressor | Log return of the TTF natural gas futures series on the previous EUA trading day, same construction. |
| `stoxx50_ret_lag1` | float64 | percent | Regressor | Log return of the Euro STOXX 50 index on the previous EUA trading day, same construction. |
| `ttf_month_end_lag1` | int8 | 0 or 1 | Optional control | 1 if the lagged TTF observation date was the last observed trading day of a calendar month (a potential rollover indicator, not a verified roll flag). 95 of 2,036 rows equal 1. |

Notes:
- Every regressor column is already lagged by one observation. They contain no
  same-day (contemporaneous) information about day t, so do not lag them again.
- Prices are forward-filled onto the EUA calendar before returns are computed. A regressor
  return is zero on a day its market was closed; the maximum price age is 7 calendar days.
- Row t is lost for the first EUA return (2019-01-02), because its lagged regressor
  return would need a return on 2018-12-31, which does not exist.
- The processed file contains no estimation/evaluation indicator. The default split and
  allowed evaluation windows are provided by `split_dataset()` and `max_evaluation_size()`.
- Columns not carried over from the raw EUA file: Open, High, Low, Vol., Change %.
- Units of the underlying prices (before taking returns): EUA in EUR (Investing.com; per-tonne
  unit not stated on the series page); Brent in US dollars per barrel (FRED/EIA); VIX in index
  points (FRED/CBOE); TTF in EUR (Yahoo Finance; per-unit basis not stated); Euro STOXX 50 in
  index points (Yahoo Finance labels the quote currency as USD, other providers list the index
  in EUR; treated as index points). Returns are unit-free percentages.

## 2. Raw EUA file

File: `data/raw/eua_yearly_futures.csv` (Investing.com export of the EUA Yearly Futures
continuous series; kept untouched). 2,041 rows, 2018-12-31 to 2026-12-04.

| Column | Used | Description |
|---|---|---|
| `Date` | Yes | Trading date, format `MM/DD/YYYY`. |
| `Price` | Yes | Daily closing price (provider currency units). |
| `Open`, `High`, `Low` | No | Daily open, high and low. |
| `Vol.` | No | Daily volume (text with K/M suffix). |
| `Change %` | Check only | Provider's daily percentage change. Used only to confirm that our recomputed simple returns match it (maximum difference 0.005). |

Rows after 2026-12-01 (2, 3 and 4 December 2026) are present in the file but not used,
because the common sample ends on 2026-12-01.

## 3. Regressor snapshot

Files: `data/raw/regressors_snapshot.csv` and `data/raw/regressors_snapshot_meta.json`.
Frozen raw prices (levels, not returns) downloaded on the date recorded in the metadata.
Window: 2018-12-01 to 2026-12-01. Created only by `python -m forecastlab.data --refresh-snapshot`.

| Column | Series | Source | Identifier |
|---|---|---|---|
| `date` (index) | Observation date | | |
| `brent` | Brent crude oil spot price, Europe | FRED (EIA) | `DCOILBRENTEU` |
| `vix` | CBOE Volatility Index, daily close | FRED | `VIXCLS` |
| `ttf` | Dutch TTF natural gas futures, continuous series | Yahoo Finance | `TTF=F` |
| `stoxx50` | Euro STOXX 50 index level | Yahoo Finance | `^STOXX50E` |

- A blank cell means the series has no observation on that date (non-trading day).
  Dates include days when EUA did not trade; they are used for the forward-fill.
- Yahoo downloads use unadjusted prices (`auto_adjust=False`, field `Close`).
- Price units are listed in section 1. Because the dataset uses log returns, units do not affect
  the results. Yahoo Finance does not publish formal series documentation, so the TTF and Euro
  STOXX 50 unit and currency statements come from its quote pages and were not independently verified.

## 4. Snapshot metadata

File: `data/raw/regressors_snapshot_meta.json`. Validated against the snapshot every time it
is loaded.

| Field | Content |
|---|---|
| `download_date_utc` | UTC timestamp of the download (ISO format). |
| `download_window` | Start date and inclusive end date of the download. |
| `yahoo_settings` | `auto_adjust` flag and price field used. |
| `environment` | Python, pandas, numpy and yfinance versions at download time. |
| `series.<key>` | For each regressor: label, source, identifier, description, first and last observation dates and number of observations. |

## 5. Related outputs

| Path | Content |
|---|---|
| `notebooks/01_data_source_checks.ipynb` | Source, coverage and timing checks (preliminary), then the final reconciliation, alignment, sensitivity, ADF, correlation, VIF and `Change %` checks. The final sections supersede earlier numerical results. |
| `notebooks/02_exploratory_data_analysis.ipynb` | Descriptive statistics, stylised-fact tests and figures (estimation window for statistics). |
| `outputs/tables/data_alignment_summary.csv` | Missing observations, filled days, percentages and longest runs per regressor. |
| `outputs/tables/missing_data_sensitivity.csv` | Lag-1 correlations with forward-fill versus dropping filled observations. |
| `outputs/tables/regressor_diagnostics.csv` | Lagged correlations with `eua_ret` and VIF. |
| `outputs/tables/stationarity_tests.csv` | ADF statistic, p-value, selected lags and conclusion. |
| `outputs/tables/ttf_month_end_diagnostics.csv` | Flagged versus unflagged lagged TTF returns. |
| `outputs/tables/descriptive_statistics.csv` | Mean, standard deviation, range, skewness, excess kurtosis and Jarque-Bera. |
| `outputs/tables/stylised_fact_tests.csv` | Ljung-Box and ARCH-LM results. |
| `outputs/figures/fig01_eua_price.png` to `fig06_acf_squared_returns.png` | Price, returns, rolling volatility, return distribution with QQ plot, ACF/PACF of returns, ACF of squared returns. |