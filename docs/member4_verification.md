# Member 4 verification — 16 December 2026

This record combines the original integration checks with end-to-end verification
completed on the group member's Windows laptop on 16 December 2026.

## Environments

The original integration tests ran on Linux Python 3.12.16 with the pinned
project dependencies. End-to-end verification was subsequently completed on
Windows using `C:\Users\Meliena\anaconda3\envs\eua-arena\python.exe`.

## Full reproduction

```text
python reproduce.py --processes 4
Dataset: 2036 rows; selection cutoff: 2024-07-15
Evaluation window: 611 observations; horizons: [1, 2, 3, 4, 5]
Sample 2019-01-03 .. 2026-12-01; first origin 2024-07-15, 611 origins
Windows run: completed in 23s; convergence failures: none
```

The full grid contains 24,360 forecast records. The Windows CLI compared the
refit with the original distributed forecast cache. The maximum absolute forecast
difference was 0.000293104
(GARCH; percent-squared units); no missing forecasts were present in either run.
Maximum scoreboard differences across all five horizons were:

| Metric | Absolute difference |
|---|---:|
| Return RMSE | 0 |
| MAE | 0 |
| Variance RMSE | 0.0000011651 |
| QLIKE | 0.0000015920 |
| Headline mean DM p-value | 0.0000000023 |
| Headline variance DM p-value | 0.0000175060 |

All these differences are within the stated 0.0001 absolute comparison tolerance.
The per-forecast difference reflects numerical optimizer/platform differences.
The Windows comparison file is `outputs/task2_reproduction_final/cache_comparison.json`.
The original stored forecasts were preserved unchanged, so the app and
`--use-cache` mode give identical underlying numbers (formatting may differ).

### Default one-day horizon results from the fresh refit

| Mean race | RMSE | MAE | RMSE ratio vs zero | DM p (RMSE loss vs zero) |
|---|---:|---:|---:|---:|
| OLS | 1.723960 | 1.305395 | 1.004070 | 0.468318 |
| ARIMA(2,0,0) | 1.724161 | 1.313635 | 1.004187 | 0.180495 |
| Zero-return benchmark | 1.716972 | 1.307363 | 1.000000 | — |
| Historical mean | 1.717414 | 1.308989 | 1.000258 | 0.851852 |

| Variance race | Variance RMSE | QLIKE | QLIKE ratio vs rolling | DM p (QLIKE vs rolling) |
|---|---:|---:|---:|---:|
| GARCH(1,1)-t | 5.276379 | 2.061453 | 0.983042 | 0.456163 |
| Historical variance | 6.718950 | 2.376480 | 1.133268 | 0.000855 |
| Rolling 20-day variance | 5.199704 | 2.097014 | 1.000000 | — |
| EWMA (0.94) | 5.171888 | 2.042131 | 0.973828 | 0.032421 |

## Automated tests and Windows end-to-end checks

| Check | Result |
|---|---|
| Original data, model and evaluation tests | 116 passed |
| Model selection tests after skipping non-converging candidates | 13 passed |
| Integration tests on the fixed model file and refreshed manifest | 15 passed |
| Full suite on Windows | 133 passed in 17.26s |
| Full standalone reproduction on Windows | Passed; 24,360 records, five horizons, no convergence failures or missing forecasts |
| Refit compared with frozen dashboard cache | Passed; every reported scoreboard difference was below 0.0001 absolute |
| Manual Streamlit launch and browser check | Passed; user confirmed the dashboard opened and controls responded |

The original selection sweep could terminate when ARIMA(3,0,3) failed to
converge. The fixed `models.py` records a failed candidate as non-converged and
continues selection. The selected specification and frozen forecast cache were
retained. The forecast manifest was refreshed to fingerprint the fixed model
source; the cached forecasts were not regenerated or overwritten.

### UI checks and screenshots

The Windows dashboard was started with Streamlit and manually checked in a
browser; the user confirmed it opened and the controls responded. Capture live
screenshots of the Overview, Return Arena, Volatility Arena, and a changed
horizon/window for insertion in the final group report. Number them to match the
final report.

## Remaining group review
- Have the group review the fixed model selection behavior and updated manifest.
- Confirm the current frozen input data and forecast cache are the agreed submission version.
- Insert the manually captured application screenshots into the final group report.
- Complete the jointly reviewed contribution and AI-use statements and record the video.
- Review the integrated branch and agree the final files before submission.
