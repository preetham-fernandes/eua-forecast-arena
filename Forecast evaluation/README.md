# Forecast evaluation (assignment parts 2.3 and 2.4)

Out-of-sample evaluation of the OLS, ARIMA(2,0,0) and GARCH(1,1)-t models from
`src/forecastlab/models.py` against the naive benchmarks in `src/forecastlab/benchmarks.py`,
using an **expanding estimation window**.

## How to run

From the repository root (after `pip install -r requirements.txt`):

```bash
python "Forecast evaluation/forecast_engine.py" --horizon 5   # ~1 min on 4 cores, writes the forecasts
python "Forecast evaluation/evaluate.py"                      # tables, figures, summary.md
python "Forecast evaluation/evaluate.py" --evaluation-size 300 --horizons 1 5   # shorter window
python -m pytest "Forecast evaluation/test_evaluation_metrics.py" -q
```

## Files

| File | Contents |
|---|---|
| `forecast_engine.py` | Part 2.3: expanding-window loop, re-estimates every model at every origin, h = 1..5 |
| `evaluation_metrics.py` | Part 2.4, written from scratch: RMSE, MAE, QLIKE, Newey-West HAC variance, Diebold-Mariano with HLN correction, Mincer-Zarnowitz, Pesaran-Timmermann |
| `evaluate.py` | Builds the scoreboard, ratios, DM tests, optional tests, December check and figures |
| `test_evaluation_metrics.py` | 8 sanity tests of the statistics |
| `outputs/forecasts/forecasts_expanding.csv` | Every forecast: origin, target date, h, race, model, forecast, actual, training size |
| `outputs/tables/` | `scoreboard`, `loss_ratios`, `dm_tests`, `loss_differentials`, `mincer_zarnowitz`, `direction_tests`, `december_check` (CSV) |
| `outputs/figures/` | Fig. 10-11 forecasts vs realised, Fig. 12-13 cumulative loss differentials, Fig. 14 scoreboard |
| `outputs/summary.md` | Scoreboard and DM tables in Markdown |

## Design (part 2.3)

* **Split.** Estimation window up to 2024-07-15 (the model-selection cutoff, 1,425 rows), evaluation
  window 2024-07-16 to 2026-12-01 (611 trading days, 30% of the sample). Specifications were fixed by
  Member 2 on the estimation window only; nothing here re-selects them.
* **Expanding window.** At each origin t the models are re-estimated on all rows 1..t, then forecast
  t+1..t+5. 611 origins, no convergence failures. Because the window always starts on the first day,
  the forecast for a target date does not depend on the evaluation-window length, so a shorter window
  (`--evaluation-size`, minimum 250) is an exact subset of the saved forecasts. The app can therefore
  change the window and horizon instantly by reading the CSV, without refitting.
* **Horizons.** h = 1 (mandatory) to h = 5 (extra credit). 611 forecasts at h = 1, 607 at h = 5. All
  forecasters at a given horizon are compared on the same target dates; at least 250 pairs are
  required per horizon (D10).
* **No look-ahead.** OLS uses the lag-1 regressor returns observed on the origin day; steps 2..h use
  the regressors' training means (D14, D23).

## Evaluation (part 2.4)

* **Mean race** (target `eua_ret`): OLS, ARIMA vs random walk (zero return, headline) and historical
  mean. Losses RMSE and MAE.
* **Variance race** (target proxy `eua_ret_sq`): GARCH vs rolling 20-day variance (headline),
  historical variance and EWMA. Losses RMSE on the variance and QLIKE. QLIKE is computed as
  ln f + r²/f, which differs from r²/f − ln(r²/f) − 1 only by a term in r² alone (identical DM tests
  and rankings) and stays defined on the 2 evaluation days with a zero return.
* **Ratios** to every benchmark (`loss_ratios.csv`); above 1 = the model loses.
* **Diebold-Mariano**: d_t = L(model) − L(benchmark), Newey-West variance with
  max(h − 1, ⌊4(T/100)^(2/9)⌋) lags, Harvey-Leybourne-Newbold correction, Student-t(T−1) p-values.
  Each model vs each benchmark, and OLS vs ARIMA, for every loss and horizon. The loss-differential
  series are saved in `loss_differentials.csv`.

## Results (default window, 611 days)

**Mean race: the random walk wins.** At h = 1 the RMSE ratio vs the zero forecast is 1.004 for both
OLS and ARIMA (OLS MAE ratio 0.999). None of the DM tests is significant (OLS p = 0.47, ARIMA p = 0.18,
OLS vs ARIMA p = 0.98). At h ≥ 2 both models collapse to the historical mean (OLS is identical to it by
construction), and the ratios are 1.000-1.004. The OLS sign hit rate is 52.4% (Pesaran-Timmermann
p = 0.10). As expected for daily returns, there is no exploitable predictability in the mean.

**Variance race: GARCH beats the naive forecasts, but not significantly against the adaptive ones.**
QLIKE ratio vs the rolling 20-day variance is 0.983 at h = 1 and stays below 1 up to h = 5, but the DM
test is not significant (p = 0.46 at h = 1). GARCH beats the historical variance strongly at every
horizon (DM p < 0.001). EWMA has the lowest QLIKE overall; GARCH vs EWMA is not significant (p = 0.50).
On RMSE of the variance GARCH is slightly worse than the rolling variance (ratio 1.015), which shows why
QLIKE, robust to the noise in r², is the headline loss.

**December rollover check** (handover item 7): mean h = 1 losses in December (42 days) are not larger
than in other months for any model, so the contract switch does not drive the results.

`evaluate.py` regenerates all numbers; `outputs/summary.md` holds the full tables.
