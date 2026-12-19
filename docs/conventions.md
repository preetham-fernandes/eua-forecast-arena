# Conventions

Status: Member 1 data acquisition and exploratory analysis
completed. Last updated: 2026-12-19.
Source of truth for all values: `src/forecastlab/config.py`. If this file and the code disagree, the code wins and this file must be corrected.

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
  history respectively).
- All four candidate regressors are retained in the final OLS
  specification, as confirmed by Member 2 in decision D18.
  The variables were selected on economic grounds rather than
  in-sample statistical significance.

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

A real-time implementation would require timestamped market
observations or publication-aware data vintages.

### Brent lag sensitivity

A sensitivity analysis was conducted using Brent return lags
of 1, 2, 3 and 5 trading observations. All comparisons use
the same 1,421 estimation-window observations.

| Brent lag | Pearson correlation | Spearman correlation |
|---|---:|---:|
| 1 | -0.0392 | -0.0476 |
| 2 | 0.0589 | 0.0536 |
| 3 | 0.0075 | 0.0223 |
| 5 | -0.0212 | -0.0211 |

The correlations remain weak across all examined lags,
although their signs and magnitudes vary. The original
lag-1 specification is retained under the observation-date
availability assumption.

This sensitivity analysis is diagnostic only. It does not
establish historical publication-time availability or
compare out-of-sample forecasting performance.

Source: outputs/tables/brent_lag_sensitivity.csv.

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
- Extent in the 2,037-return window (2019-01-02 to
  2026-12-01):

  | Regressor | Filled observations | Percentage |
  |---|---:|---:|
  | Brent | 29 | 1.42% |
  | VIX | 22 | 1.08% |
  | TTF | 53 | 2.60% |
  | Euro STOXX 50 | 46 | 2.26% |

  The longest consecutive filled run was two EUA trading
  observations. All observations satisfied the seven-day
  staleness requirement.

- Missing-data sensitivity was evaluated by excluding rows
  whose lagged return intervals did not start and end on
  observed price dates.

  | Regressor | Rows excluded | Absolute correlation change |
  |---|---:|---:|
  | Brent | 44 | 0.0016 |
  | VIX | 44 | 0.0001 |
  | TTF | 76 | 0.0014 |
  | Euro STOXX 50 | 62 | 0.0024 |

  The maximum absolute change in Pearson correlation was
  0.0024, indicating that the reported pairwise correlations
  are insensitive to the examined missing-data treatment.

- Sources: outputs/tables/data_alignment_summary.csv and
  outputs/tables/missing_data_sensitivity.csv.

## 7. TTF month-end flag

- `ttf_month_end_lag1 = 1` when the lagged observation date
  corresponds to the last observed trading day of a calendar
  month in the TTF series.

- If that day is not an EUA trading day, the flag is placed
  on the next EUA trading day. In the current dataset, all
  identified month-end dates coincide with EUA trading days.

- The flag is a potential rollover indicator, not a verified
  contract-roll indicator.

- A total of 96 month-ends were identified. The December 2018
  observation falls on the first row lost during lagging,
  leaving 95 flagged observations in the modelling dataset.

- The estimation sample contains 66 flagged and 1,359
  unflagged observations.

  | Statistic | Flagged | Unflagged |
  |---|---:|---:|
  | Observations | 66 | 1,359 |
  | Mean absolute return (%) | 5.572 | 3.864 |
  | Median absolute return (%) | 3.449 | 2.746 |
  | Standard deviation (%) | 7.970 | 5.623 |
  | Maximum absolute return (%) | 31.678 | 41.278 |

- Flagged observations exhibit larger mean and median absolute
  returns and higher return variability. However, the analysis
  does not establish that these differences are caused by
  futures contract rollover.

- TTF returns remain unaltered in the production dataset.
  Member 2 retains the original returns in the OLS
  specification and conducts a separate robustness check,
  as documented in decision D22.

Source: outputs/tables/ttf_month_end_diagnostics.csv.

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

## 12. Exploratory findings

### Analysis sample

All descriptive statistics, formal statistical tests,
correlations and regressor diagnostics use the estimation
sample of 1,425 observations, covering 2019-01-03 to
2024-07-15.

The Brent lag sensitivity analysis uses a common subset
of 1,421 estimation observations. Missing-data sensitivity
uses regressor-specific estimation subsets.

Figures 1-3 show the full available sample, with the
model-selection cutoff marked.

Figures 4-7 use the estimation sample only.

| Figure | Description | Sample |
|---|---|---|
| 1 | EUA closing prices | Full price sample |
| 2 | EUA daily log returns | Full modelling sample |
| 3 | 20-observation rolling volatility | Full modelling sample |
| 4 | Return distribution and normal Q-Q plot | Estimation |
| 5 | ACF and PACF of returns | Estimation |
| 6 | ACF of squared returns | Estimation |
| 7 | Correlation matrix | Estimation |

### Descriptive statistics and fat tails

EUA daily log returns have a mean of 0.0689%, standard
deviation of 2.8207%, skewness of -0.3993 and excess
kurtosis of 4.0932.

The Jarque-Bera statistic is 1,032.6734, with a p-value
of approximately 5.73e-225, rejecting normality.

The histogram and normal Q-Q plot provide complementary
visual evidence of heavy tails.

All four lagged explanatory variables also reject
normality at the 5% significance level.

Brent returns exhibit particularly extreme observations,
with a minimum of -64.3699%, maximum of 41.2023% and
excess kurtosis of 86.7358. These observations are
retained in the dataset.

### Stationarity

ADF tests were conducted on EUA prices, log prices,
returns, squared returns and the four lagged regressors.

| Series | Specification | ADF statistic | P-value |
|---|---|---:|---:|
| EUA price | Constant | -1.264 | 0.6456 |
| EUA price | Constant and trend | -1.398 | 0.8614 |
| Log EUA price | Constant | -1.317 | 0.6215 |
| Log EUA price | Constant and trend | -1.426 | 0.8531 |
| EUA returns | Constant | -16.394 | 2.679e-29 |
| Squared EUA returns | Constant | -8.092 | 1.374e-12 |
| Brent lag-1 returns | Constant | -6.883 | 1.414e-09 |
| VIX lag-1 log changes | Constant | -13.069 | 1.979e-24 |
| TTF lag-1 returns | Constant | -18.022 | 2.693e-30 |
| STOXX 50 lag-1 returns | Constant | -9.018 | 5.875e-15 |

The unit-root null hypothesis cannot be rejected for EUA
prices or log prices under either deterministic
specification.

The unit-root null hypothesis is rejected at 5% for
EUA returns, squared returns and all four lagged
explanatory variables.

These results support modelling returns rather than
price levels and using d = 0 in the ARIMA return model.

### Return autocorrelation

The ACF and PACF indicate weak serial dependence in
EUA returns, without an unambiguous ARMA order.

Ljung-Box tests reject the joint null hypothesis of
no autocorrelation at all examined lag lengths.

| Lags | Statistic | P-value |
|---|---:|---:|
| 5 | 21.5751 | 6.3047e-04 |
| 10 | 26.7804 | 2.8210e-03 |
| 20 | 45.5572 | 9.2674e-04 |

The results motivate investigating autoregressive and
moving-average return models. They do not establish
forecasting superiority over benchmark models.

### Volatility clustering and ARCH effects

The return time series and 20-observation rolling
standard deviation exhibit periods of elevated and
reduced volatility.

The ACF of squared returns shows positive serial
dependence across several early lags, with the
lag-1 autocorrelation approximately 0.174.

Ljung-Box tests on squared returns:

| Lags | Statistic | P-value |
|---|---:|---:|
| 5 | 145.2994 | 1.3360e-29 |
| 10 | 182.8731 | 5.9303e-34 |
| 20 | 208.3689 | 2.4691e-33 |

ARCH-LM tests on demeaned EUA returns:

| Lags | Statistic | P-value |
|---|---:|---:|
| 5 | 97.9369 | 1.4380e-19 |
| 10 | 106.4296 | 2.7942e-18 |

All tests reject their respective null hypotheses at
the 5% significance level.

These findings provide evidence of volatility clustering
and conditional heteroskedasticity, motivating the
investigation of GARCH-family models.

The observed heavy tails also motivate considering
Student-t innovations.

### Correlation and multicollinearity

| Regressor | Pearson correlation with EUA | VIF |
|---|---:|---:|
| Brent (t-1) | -0.0443 | 1.090 |
| VIX (t-1) | -0.0216 | 1.293 |
| TTF (t-1) | -0.0621 | 1.019 |
| Euro STOXX 50 (t-1) | -0.0194 | 1.333 |

All four explanatory variables exhibit weak negative
lagged Pearson correlations with EUA returns.

The strongest absolute pairwise correlation among the
explanatory variables is between VIX and Euro STOXX 50
(-0.4695).

VIF values range from 1.019 to 1.333, providing no
indication of problematic linear multicollinearity
among the selected regressors.

Weak pairwise correlations do not establish the absence
of joint predictive information. Predictive performance
is assessed through the subsequent modelling and
out-of-sample forecasting exercise.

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

### Statistical export conventions

- Statistical calculations use unrounded numerical values.
- Hypothesis-testing conclusions are determined before
  rounding or presentation formatting.
- CSV exports preserve the available numerical precision
  of descriptive statistics, ADF tests, Ljung-Box tests
  and ARCH-LM tests.
- Scientific notation is used when reporting very small
  p-values.
- Where a p-value is stored as zero due to numerical
  underflow, it is reported as p < 0.001 rather than
  p = 0 in the report.
- Rounding is applied for presentation only.
- Figures are exported at 300 DPI.
- Autocorrelation lag axes are expressed in trading
  observations rather than calendar days.
- Return units are percentages and squared-return units
  are percentage squared.