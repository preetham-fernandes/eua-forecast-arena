# Application — draft for the group report

The EUA Forecast Arena was implemented in Streamlit as a five-page interactive
research dashboard. The Overview introduces the carbon futures series and reports
separate winners for the conditional-mean and conditional-variance races. A Data
Explorer enables users to inspect the price path, returns, rolling volatility,
distributions and correlations of the target and four lagged explanatory
variables, without altering the estimation or evaluation settings. The Return
and Volatility Arenas present realised-versus-forecast plots, race-specific
scoreboards, loss ratios, cumulative loss differentials and Diebold–Mariano
tests with HAC-adjusted variance and the Harvey–Leybourne–Newbold correction.
The Methodology page records the fixed model specifications and provides
diagnostic tables, limitations and reproduction commands.

The sidebar allows a trailing evaluation window and a horizon of one to five
trading observations to be selected. To prevent model-selection leakage, the
selection cutoff remains fixed at 15 July 2024. The application's forecast
cache contains the original expanding-window forecasts, with each model
re-estimated at each origin using the available history. Because each individual
forecast is invariant to the length of the trailing evaluation window, the
interface filters the original forecast grid and reevaluates losses and tests
on the selected aligned observations rather than redundantly refitting hundreds
of models on every interaction. The user can also refit a selected individual
origin through the model audit panel. The window control enforces at least
250+h−1 observations, and the evaluator rejects any race/horizon with fewer than
250 valid matched pairs. All variance forecasts must be strictly positive.

At the default setting of h=1 and 611 evaluation observations, the mean race's
lowest RMSE is obtained by the zero-return benchmark (approximately 1.717%),
while OLS has a slightly lower MAE than the benchmark. In the variance race,
EWMA has the lowest QLIKE (approximately 2.042), and GARCH obtains a QLIKE ratio
of approximately 0.983 relative to the rolling 20-observation benchmark.
The corresponding two-sided DM p-value of approximately 0.456 provides
insufficient evidence to reject equal expected loss at the 5% level. This
distinguishes a numerical win from a statistically significant improvement.

The backend is shared with the standalone reproduction script, which rebuilds
the modelling data from the frozen files and re-estimates the selected models
at every origin, independently of Streamlit. A fast cache mode instead verifies
and reevaluates the distributed forecasts using the same functions as the
dashboard. Windows end-to-end verification re-estimated the selected models at all origins and
produced 24,360 forecast records with no convergence failures or missing forecasts.
The full Windows test suite passed (133 tests). A non-converging ARIMA(3,0,3)
selection candidate is now recorded and skipped, allowing the sweep to continue;
the selected forecasting specifications and frozen forecast cache were retained.
The refit scoreboard matched the cache within 0.0001 absolute tolerance. Small
optimizer differences between platforms may affect individual forecast values.

Limitations include the undocumented contract-switch convention of the EUA
continuous futures series, the assumption that observation dates correspond to
availability dates, the noise in squared-return variance proxies, and the
restricted historical evaluation period. The dashboard compares forecasting
accuracy rather than simulating a trading strategy or guaranteeing future
returns.

## Insert application screenshots in the final report

Replace these notes with screenshots that you capture from the actual running
application (see docs/member4_walkthrough.md). Update figure numbers to follow
the group's existing figures.

- Figure [N]. Overview of EUA Forecast Arena and the two separate races.
- Figure [N+1]. The one-step-ahead return race with scoreboards and realised returns.
- Figure [N+2]. Conditional-variance race with GARCH and naive benchmarks.
- Figure [N+3]. Updated scoreboards after changing the evaluation window and horizon.

Review, adapt and integrate this draft into the group report; do not submit
placeholder figure labels or sign contribution/AI declarations until reviewed.
