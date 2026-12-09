# Handover: Member 2 → Member 3 (models and benchmarks)

Branch: `models` (built on top of `data`, commit `ec00564`). Owner: Member 2. Date: 2026-12-09.

## 1. What is ready

| File | Contents |
|---|---|
| `src/forecastlab/models.py` | OLS, ARIMA, GARCH: fit, forecast, model selection, residual diagnostics |
| `src/forecastlab/benchmarks.py` | Naive benchmarks for returns and variance |
| `tests/test_models.py` | 12 tests, all passing: `python -m pytest tests/test_models.py -v` |
| `notebooks/03_models.ipynb` | Model selection, estimation, diagnostics and figures |
| `outputs/figures/fig07–fig09`, `outputs/tables/` | Figures and tables for the Models section |
| `docs/decisions.md` | D18–D23 (Member 2 decisions) |
| `requirements.txt` | `arch==9.0.0` added (GARCH package) |

Selected specifications (chosen on data up to 2024-07-15 only):

- **OLS:** all four lag-1 regressors, HAC standard errors
- **ARIMA(2,0,0):** AR(2) with constant
- **GARCH(1,1):** Student-t errors, constant mean

## 2. One signature for every forecaster

```python
forecast = f(train, h, next_regressors)   # -> np.ndarray of length h
```

- `train`: rows of `load_data()` up to and including the forecast origin. The model is re-estimated on `train` at every call. The specification never changes.
- `h`: horizon (positive integer). Element `k-1` of the result is the forecast for `k` days after the origin.
- `next_regressors`: the lag-1 regressor row of the **first forecast date**, `df.iloc[i + 1][config.REGRESSOR_LAG_COLS]`. These are returns observed on the origin day, so this is not look-ahead. Only OLS uses it. All other functions accept and ignore it, so you can call every forecaster the same way.

Registries (dicts of name → function):

| Dict | Forecasts | Compare with | Members |
|---|---|---|---|
| `models.RETURN_MODELS` | `eua_ret` (%) | `eua_ret` | `ols`, `arima` |
| `benchmarks.RETURN_BENCHMARKS` | `eua_ret` (%) | `eua_ret` | `zero_mean`, `hist_mean` |
| `models.VARIANCE_MODELS` | variance (%²) | `eua_ret_sq` | `garch` |
| `benchmarks.VARIANCE_BENCHMARKS` | variance (%²) | `eua_ret_sq` | `hist_var`, `rolling_var`, `ewma_var` |

## 3. Example forecasting loop (tested on the real data)

```python
from forecastlab import config as cfg, models as md, benchmarks as bm
from forecastlab.data import load_data, split_dataset

df = load_data()
est, ev = split_dataset(df)            # or split_dataset(df, evaluation_size=...)
H = 5
X_COLS = list(cfg.REGRESSOR_LAG_COLS)

rows = []
for i in range(len(est) - 1, len(df) - 1):     # origin = row i
    train = df.iloc[: i + 1]                    # expanding window
    # rolling window instead: df.iloc[i + 1 - len(est) : i + 1]
    nxt = df.iloc[i + 1][X_COLS]
    for name, f in {**md.VARIANCE_MODELS, **bm.VARIANCE_BENCHMARKS}.items():
        try:
            path = f(train, H, nxt)
        except md.ModelFitError:
            path = [float("nan")] * H           # record as missing, do not crash
        for h in range(1, H + 1):
            if i + h < len(df):
                rows.append((df.index[i], name, h, df.index[i + h],
                             path[h - 1], df[cfg.EUA_RET_SQ_COL].iloc[i + h]))
# For return forecasts: use RETURN_MODELS / RETURN_BENCHMARKS and cfg.EUA_RET_COL.
```

With the default split this gives 611 forecasts at h = 1 (the first target date is 2024-07-16, the first evaluation day) and 607 at h = 5.

## 4. Things to know

1. **Runtime.** ARIMA is the slow one: about 1 second per fit, so roughly 10–15 minutes for 611 origins. OLS and the benchmarks are instant, and GARCH is fast. Run the loop once and save the forecasts to a file (for example in `outputs/`), so the app (Member 4) reads saved results instead of refitting live.
2. **Convergence failures.** A failed fit raises `models.ModelFitError`. Record a missing value and keep going. Per D10, each horizon still needs at least 250 valid, commonly aligned forecast–actual pairs.
3. **Units.** Returns are in percent and variances in percent². Do not rescale anything. All variance forecasts are strictly positive, so QLIKE is safe.
4. **Variance target.** GARCH forecasts the variance of (r − μ), while the proxy is r². The difference, μ² ≈ 0.008, is negligible next to an average r² of about 8.
5. **Multi-step behaviour (expected, not a bug):**
   - OLS: steps 2..h use the training means of the regressors, so the forecast equals the historical mean.
   - AR(2): converges to the historical mean within a few steps.
   - Benchmarks: flat over the horizon.
   - GARCH: reverts towards the long-run variance (about 7.5, half-life about 13.6 days).
6. **Expected results.** Mean predictability is weak (OLS R² = 0.007), so the return models may not beat the benchmarks, and DM tests may be insignificant. Report that honestly, as agreed. GARCH is where gains are most likely.
7. **December rollover.** The target is a yearly futures series, so check whether forecast errors are unusually large around the December contract switch, and document what you find.
8. **Horizons.** These are still an open item in `config.py`. h = 1 is required, and a longer horizon earns extra credit. The functions work for any `h`.

## 5. Please do not

- Change the specifications (ARIMA order, GARCH type, regressors) or re-select them using evaluation data. If you think a change is needed, raise it with the group and log it in `decisions.md`.
- Re-lag or rescale the dataset, or use `eua_ret_sq` as a predictor.
- Edit `models.py` or `benchmarks.py` without telling Member 2. Run `tests/test_models.py` after any change.

Questions: ask Member 2 (Nandhini).
