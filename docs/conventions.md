# Conventions

Status: agreed by Member 1 (data); to be reviewed by Members 2-4. Last updated: 2026-12-07.
Source of truth for all values: `src/forecastlab/config.py`. If this file and the code
disagree, the code wins and this file must be corrected.

## 1. Target series and returns

- Target: the daily closing price of the European Union Carbon Permits Allowance (EUA)
  Yearly Futures continuous series, exported from Investing.com
  (`data/raw/eua_yearly_futures.csv`, untouched).
- The forecasting target is the return of this published continuous series. It is NOT
  described as a roll-adjusted EUA return series: how the provider handles contract
  switches is not documented, and our December checks around contract expiry were
  inconclusive (see Known limitations).
- Returns are log returns in percent: `r_t = 100 * ln(P_t / P_{t-1})`.
  All return columns in the processed dataset are already in percent. Do not multiply
  them by 100 again.
- Variance proxy: `eua_ret_sq = eua_ret ** 2` (percent squared), the squared daily return.

## 2. Sample and calendar

- The EUA trading calendar is the master calendar and is never altered.
- Raw file: 2,041 prices from 2018-12-31 to 2026-12-04. The first price (2018-12-31) is
  only used to compute the first return.
- Common end date: 2026-12-01 (hard-coded in `config.SAMPLE_END`). Brent (FRED) is the
  series that ends earliest, so the last 3 EUA trading days (2, 3 and 4 December 2026)
  are not used. The end date is fixed so that results do not change when providers publish
  new observations.
- 2,037 EUA returns exist from 2019-01-02 to 2026-12-01. The first return (2019-01-02) is
  lost to the one-day lag, so the modelling dataset has 2,036 rows from 2019-01-03 to
  2026-12-01.

## 3. Explanatory variables

| Column | Variable | Source | Identifier |
|---|---|---|---|
| `brent_ret_lag1` | Brent crude oil spot price (Europe) | FRED (EIA) | `DCOILBRENTEU` |
| `vix_ret_lag1` | CBOE Volatility Index (log change of the index level) | FRED | `VIXCLS` |
| `ttf_ret_lag1` | Dutch TTF natural gas futures, continuous series | Yahoo Finance | `TTF=F` |
| `stoxx50_ret_lag1` | Euro STOXX 50 index | Yahoo Finance | `^STOXX50E` |

- Every regressor enters only as its log return in percent, lagged by one observation on
  the aligned EUA trading calendar (`config.LAG = 1`). The columns are already lagged:
  do not lag them again. No contemporaneous regressor returns exist in the dataset.
- The candidate set was screened independently for data availability, reliability and
  reproducibility. Brent futures (`BZ=F`), coal (API2) and electricity were considered and
  excluded (redundant with FRED Brent, no reliable free daily data, no free long daily
  history respectively). Final regressor choice within this set is Member 2's decision.

## 4. Forecast origin and target

The forecast origin is defined as the end of trading day (t-1), after all relevant market
closing observations for that day. The forecasting target is the next recorded EUA
close-to-close percentage log return on day (t).

Because some regressor markets close after the EUA settlement, part of the target return
interval may already have elapsed at the forecast origin. The results are therefore
interpreted as forecasts of the next recorded daily return, rather than as returns
achievable through a tradable strategy.

## 5. Information availability

The historical forecasting exercise assumes that each regressor's recorded observation is
available by the end of its observation date. Historical publication timestamps and
real-time data vintages are not available in the collected dataset.

Publication delays, particularly for the FRED/EIA Brent spot price series, and subsequent
data revisions are not explicitly modelled. This introduces a potential
information-availability limitation, and the exercise should therefore be interpreted as
conditional on the observation-date availability assumption.

All explanatory-variable returns are lagged by one observation on the aligned EUA trading
calendar. No contemporaneous explanatory-variable returns are used.

A real-time implementation would require timestamped market observations or
publication-aware data vintages. Additional regressor lags may be considered as a
robustness check.

## 6. Missing data and non-trading days

- Regressor prices are forward-filled onto the EUA calendar: on an EUA trading day on
  which a regressor market had no observation (holiday), the last available price is used,
  so the regressor return that day is zero. Observations on days when EUA did not trade are
  used for the fill. EUA prices are never filled.
- Staleness limit: a filled price may be at most 7 calendar days old
  (`config.MAX_STALENESS_DAYS`). Exactly 7 is allowed; more raises an error.
- Blank values in FRED series (non-publication days) are treated as missing observations.
  Duplicate dates, infinite or unparseable prices and any missing EUA price are rejected
  with an error rather than cleaned silently.
- Extent in the 2,037-return window (2019-01-02 to 2026-12-01): Brent 29 filled days
  (1.42%), VIX 22 (1.08%), TTF 53 (2.60%), Euro STOXX 50 46 (2.26%). The longest filled
  run was 2 EUA trading days. A drop-based alternative changed the lag-1 correlations by
  at most 0.009, so the choice has negligible effect on results.
- A drop-based alternative (omitting rows whose lagged return interval did not start and end on real observation days; 44 to 76 of 1,425 estimation rows) changed the lag-1 correlations by at most 0.0024, so the choice has negligible effect on results.

## 7. TTF month-end flag

- `ttf_month_end_lag1 = 1` when the lagged observation date was the last observed trading
  day of a calendar month in the TTF series. If that day is not an EUA trading day, the
  flag is placed on the next EUA trading day (where the forward-filled return captures the
  move). In the current data all month-end days are EUA trading days, so both rules agree.
- It is a potential rollover indicator based on the last observed trading day of the
  month, not a verified contract-roll indicator. Month-end TTF returns were larger on
  average than on other days in the estimation window (mean absolute return 5.57% versus
  3.98%), but the cause was not established.
- TTF returns are not altered. Adding the flag as a regressor does not correct an
  artificial TTF return; handling of flagged days is Member 2's modelling decision.
- 96 month-ends were identified; the one belonging to December 2018 falls on the first
  row, which is dropped (see section 2), leaving 95 flagged rows in the dataset.
- Month-end TTF returns were larger on average than on other days in the estimation window
(mean absolute return 5.57% over 66 flagged rows versus 3.86% over 1,359 other rows), but the
cause was not established.

## 8. Estimation, evaluation and model selection

- Default split: `n_estimation = int(n_rows * 0.70)` (floor), applied to the 2,036
  modelling rows: 1,425 estimation rows (2019-01-03 to 2024-07-15) and 611 evaluation rows
  (2024-07-16 to 2026-12-01).
- Fixed model-selection cutoff: 2024-07-15 (`config.MODEL_SELECTION_CUTOFF`).
  1. Model specifications (variables, orders, window choices) are selected using data up to
     the cutoff only.
  2. Changing the evaluation window must not change the specifications selected using the
     original estimation period.
  3. Observations after the cutoff may be used for rolling or expanding re-estimation, but
     never for retrospective model selection.
- Evaluation window bounds enforced by `split_dataset()`: at least 250 rows
  (`config.MIN_VALID_FORECASTS`) and at most the number of rows after the cutoff
  (`max_evaluation_size(df)`, currently 611). The interactive window can therefore shrink
  but not extend into the model-selection period.
- Horizon-specific validation belongs to the forecasting engine (Member 3), not to the data
  layer. For each horizon, the number of valid, commonly aligned forecast-actual pairs must
  be at least 250, after allowing for model convergence failures.
- Forecast horizons (h = 1 mandatory; a longer horizon earns extra credit) are not yet
  fixed in `config.py`: open item for the group.

## 9. Rules for downstream modules

- Use `load_data()` from `forecastlab.data` and the column names in `config.MODEL_COLUMNS`;
  never edit or recompute the dataset.
- `eua_ret` is the target for OLS and ARIMA and the return series for GARCH. Variance
  forecasts must be in percent-squared units to match `eua_ret_sq`.
- `eua_ret_sq` is the evaluation proxy for variance. It must not be used as a contemporaneous
  OLS predictor, because it contains information about the target.
- Multi-step OLS forecasts must not use future realised explanatory variables.

## 10. Reproducibility

- Normal execution (`load_data()`, `reproduce.py`, the application) uses the committed
  snapshot `data/raw/regressors_snapshot.csv` and `regressors_snapshot_meta.json` and needs
  no internet access. A missing snapshot raises `FileNotFoundError`.
- The snapshot is refreshed only by an explicit command:
  `python -m forecastlab.data --refresh-snapshot`. A refresh changes the data, so it must
  not be run without the group's agreement. Downloads are validated before the old
  snapshot is replaced; a failed refresh leaves it unchanged.
- The snapshot metadata records the download date, sources, identifiers, coverage and
  library versions.

## 11. Known limitations

- EUA series: contract-switch treatment of the published continuous series is unknown;
  December expiry-window checks were inconclusive.
- Regressor availability: observation dates are treated as availability dates (section 5).
  FRED Brent lagged the market by about three trading days in the snapshot.
- TTF (Yahoo continuous series) is thinly traded, has month-end return patterns and its
  contract definition was not independently verified.
- Data redistribution: the raw files are included under the assignment's allowance for
  CSVs with documented source and download date; provider terms were not checked.

## 12. Exploratory findings (estimation window, 1,425 rows, 2019-01-03 to 2024-07-15)

Statistics and tests use the estimation window only. Plots show the full sample with the
model-selection cutoff marked. Source: `notebooks/02_exploratory_data_analysis.ipynb`
(tables and figures in `outputs/`).

- Fat tails: `eua_ret` has mean 0.069% and standard deviation 2.82% per day, skewness -0.40 and
  excess kurtosis 4.09. The Jarque-Bera statistic is 1,032.7 (p < 0.001), so normality is
  rejected. All four lagged regressors also reject normality.
- Brent outliers: `brent_ret_lag1` has range -64.37% to +41.20%, skewness -3.12 and excess
  kurtosis 86.7. These extremes are consistent with the April 2020 oil-price collapse and
  rebound. The data are not altered; how to treat them (for example robust standard errors,
  or a check without those days) is Member 2's decision.
- Return autocorrelation: Ljung-Box rejects no autocorrelation in `eua_ret` at 5, 10 and 20 lags
  (p = 0.0006, 0.0028, 0.0009). The dependence is small: the largest autocorrelation is 0.068
  (lag 2), and only lags 1, 2, 5 and 13 lie outside the approximate +/-0.052 band. The plots show
  no clear ARIMA order, so orders must be chosen by Member 2 using the estimation window only.
- Volatility clustering: squared returns are strongly autocorrelated (Ljung-Box statistics 145.3,
  182.9, 208.4 at 5, 10, 20 lags, all p < 0.0001) and ARCH-LM rejects at 5 and 10 lags
  (97.9 and 106.4, p < 0.0001). The squared-return autocorrelation is 0.174 at lag 1 and is
  outside the band at lags 1-7 and 9, with isolated exceedances at 13 and 19. Persistence is
  therefore moderate, around two weeks. The ACF band assumes independent data, so with heavy
  tails the later exceedances should not be over-interpreted.
- Stationarity: the ADF test rejects a unit root at 5% for `eua_ret`, `eua_ret_sq` and the four
  lagged regressors (AIC lag selection). The result is unchanged under BIC and fixed lags of 5, 10
  and 20.
- Regressors: lagged correlations with `eua_ret` are small and negative (Brent -0.0443, VIX
  -0.0216, TTF -0.0621, Euro STOXX 50 -0.0194). Variance inflation factors range from 1.02 to 1.33.
  Limitation: heavy tails weaken the ARCH-LM and Ljung-Box tests, so Member 2 must repeat them on
  model residuals.

### Lag conventions used in the exploratory analysis

| Analysis | Lags | Applied to |
|---|---|---|
| ACF and PACF plots | 20 | `eua_ret` |
| ACF plot of squared returns | 40 | `eua_ret_sq` |
| ADF test | AIC selection; robustness with BIC and fixed 5, 10, 20 | all modelled series |
| Ljung-Box | 5, 10, 20 | `eua_ret`, `eua_ret_sq` |
| ARCH-LM | 5, 10 | demeaned `eua_ret` |
| Rolling volatility plot | 20 (trailing) | `eua_ret` |

All lags were fixed before the tests were run, and all results are reported.