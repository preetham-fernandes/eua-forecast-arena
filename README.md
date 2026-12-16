# EUA Forecast Arena

Interactive forecasting horserace for daily EU carbon allowance (EUA) yearly
futures returns and conditional variance. FIN41660 Financial Econometrics,
UCD Michael Smurfit Graduate Business School.

The application uses the group's completed frozen data, econometric models,
expanding-window forecasting engine and evaluation statistics. It is an offline
research dashboard, not an investment advice or live trading application.

## Quick start

Use Python 3.14.6 if available (the group's original environment). The pinned
package versions in this file were installed and tested on Linux Python 3.12.16
as well. The original full environment freeze is retained in
`docs/requirements_original.txt`; the root requirements list contains the direct
project dependencies and avoids platform-specific packages from that freeze.

Unzip the project, open a terminal **in the directory containing this README**, then:

**Windows (PowerShell):**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

If only Python 3.12 is installed, use `py -3.12` on the first line instead.
Using the virtual environment's executable explicitly avoids PowerShell execution
policy problems.

**macOS / Linux:**

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app/streamlit_app.py
```

Use `python3.12` instead if that is your installed interpreter. Open the local
URL printed by Streamlit (normally <http://localhost:8501>). Internet is needed
for dependency installation only; the app and reproduction exercise use local
CSV inputs. Stop the server with Ctrl+C.

## Dashboard walkthrough

1. **Overview:** dataset counts, closing price and separate winners for the mean
   and variance races, ranked by RMSE and QLIKE respectively.
2. **Data explorer:** independently select a display range; inspect price,
   return, rolling volatility, distribution, lagged regressors, correlation
   and descriptive statistics, with a CSV export.
3. **Return arena:** OLS, ARIMA(2,0,0), random-walk/zero-return and historical
   mean forecasts. Inspect RMSE, MAE, ratios, realised-versus-forecast charts,
   cumulative loss differentials, DM (HAC + HLN), supplementary tests, and
   download aligned forecasts.
4. **Volatility arena:** GARCH(1,1)-t, historical variance, rolling 20-day
   variance and EWMA (0.94). The target is squared returns, not realised
   standard deviation. Inspect variance RMSE, QLIKE, ratios and DM.
5. **Methodology:** modelling design, pre-cutoff diagnostics, limitations and
   CLI commands.

In the sidebar, adjust the horizon h=1–5 and trailing evaluation length.
The upper limit is the number of rows after the model-selection cutoff (611).
The lower limit is 250+h−1: a forecast with origin no earlier than the
initial estimation endpoint needs h−1 additional rows before the first
target. Each race must retain at least 250 common forecast–actual pairs after
dropping failures, as enforced by the evaluator.

A forecast made with an expanding window depends on its origin, not on the
chosen evaluation-window length. Therefore the application reads the genuine
precomputed forecasts, then recomputes all metrics and tests on the selected
subset. This avoids hundreds of redundant model fits per widget change.
An optional **Model details → Audit a forecast by refitting its origin** button
runs all original model functions on the selected origin's history and compares
the results with the stored forecasts. The app does not optimize the model
specifications on evaluation data.

## Reproduce the results (no Streamlit)

Use the same interpreter as the app. Examples below show `python`; on Windows
substitute ` .\.venv\Scripts\python.exe` if you did not activate the environment.

```bash
# Required full reproduction from frozen raw data: refit at every origin.
python reproduce.py

# Optional shorter evaluation window and selected horizons (still refits).
python reproduce.py --evaluation-size 300 --horizons 1 5 --processes 4

# Fast exact dashboard evaluation using the original verified forecast cache.
python reproduce.py --use-cache --evaluation-size 611 --horizons 1 2 3 4 5

# Custom output destination (avoids writing over an earlier run).
python reproduce.py --output outputs/my_reproduction --processes 2
```

The default command loads and validates the raw inputs, calls the original
OLS, ARIMA and GARCH functions and naive benchmarks for every origin, runs
the same evaluation used by Streamlit, and prints each race's scoreboard.
It writes the full generated forecast grid, aligned forecast tables, scoreboard,
loss ratios, DM results (including HAC long-run variance), loss differentials,
and supplementary statistics to `outputs/reproduction/`.
It also compares the fresh scoreboard to the distributed cache when available.
The original teammates' outputs and raw data are not overwritten. Cache mode
is explicitly evaluation-only and is **not** a substitute for the full refit.

Expected default: 2,036 rows, 1,425 initial estimation rows, 611 evaluation
observations, 611 aligned pairs at h=1, 607 at h=5 (if there are no failed fits).
On the integration test machine the full refit took 44–61 seconds with four workers;
other machines may take several minutes. Numerical optimizers can differ slightly
between platforms; compare at reasonable tolerance, not bit-for-bit. The
evaluation-only command and app use exactly the same cache and evaluation code.

`--processes 1` is available for slower machines or troubleshooting. The
forecast-engine worker initializer also supports Windows' spawn-based multiprocessing.

## Data

Daily closing price of the EUA Yearly Futures continuous series
(Investing.com export, `data/raw/eua_yearly_futures.csv`, untouched). The sample
runs from 2019-01-03 to 2026-12-01, 2,036 observations after the lag.

| Variable | Source | Identifier |
|---|---|---|
| EUA futures | Investing.com CSV | EU Carbon Permits Allowance Yearly Futures |
| Brent crude oil | FRED | DCOILBRENTEU |
| VIX | FRED | VIXCLS |
| TTF natural gas | Yahoo Finance | TTF=F |
| Euro STOXX 50 | Yahoo Finance | ^STOXX50E |

The dated regressor snapshot and metadata are in `data/raw/`. Returns are
100 × log(P_t/P_{t−1}); the four regressors are lagged by one observation.
Regressor prices on the EUA calendar are forward-filled for at most 7 calendar
days. See `docs/conventions.md` and `docs/data_dictionary.md`.

Build processed data offline:

```bash
# macOS/Linux (Windows PowerShell: $env:PYTHONPATH="src")
PYTHONPATH=src python -m forecastlab.data
```

The existing source-refresh command `PYTHONPATH=src python -m forecastlab.data --refresh-snapshot`
changes the experiment and requires group agreement. Do not refresh for normal
reproduction. The cache manifest records SHA-256 hashes of the frozen inputs,
source model definitions, forecasting engine and supplied forecast CSV; if
these change, the dashboard stops rather than silently presenting stale results.
The manifest is an integrity check, not an independent proof of forecast provenance.

## Tests

```bash
python -m pytest tests/test_data.py "Forecast evaluation/test_evaluation_metrics.py" -q
python -m pytest tests/test_models.py -q
python -m pytest tests/test_integration.py tests/test_app.py -q
```

The integration tests verify schema, dates, actuals, horizons, positive variance,
expected split, no duplicate keys, common-sample minimum, invalid windows,
original scoreboards, CLI/app equivalence, a selected-origin refit and page
navigation/controls with Streamlit AppTest. See `docs/member4_verification.md`
for observed results and known limitations.

The Windows full suite passes after the model-selection sweep was hardened to skip
non-converging candidates such as ARIMA(3,0,3). See `docs/member4_verification.md`
for the Windows test result and full reproduction/cache comparison. Platform-specific
optimizer differences may cause small forecast-value differences.

## Repository layout

```text
app/streamlit_app.py                Interactive Streamlit dashboard
src/forecastlab/                    Shared data, models, benchmarks, integration
Forecast evaluation/                Original engine, evaluator, saved forecast grid
reproduce.py                       Standalone full reproduction and fast cache mode
data/raw/                          Frozen original inputs and source metadata
data/processed/                    Existing modelling dataset
notebooks/                         EDA and model-selection notebooks
tests/                             Original tests + integration and UI tests
outputs/                           Teammates' diagnostic tables and figures
docs/                              Conventions, decisions, AI log, Member 4 guide
report/                            Application section draft for group report
.streamlit/config.toml              Dashboard theme and server settings
requirements.txt                   Pinned direct dependencies
```

Original team files were preserved except for the engine's portable worker
initialization / optional output destination, README and requirements. The
app-specific shared adapter is in `src/forecastlab/integration.py`; evaluator
math and final model specifications are unchanged.

## Limitations

- No verified continuous futures contract-switch adjustment.
- Observation dates are treated as availability dates; publication timing and
  revisions are not modelled.
- Squared daily returns are a noisy realised variance proxy.
- QLIKE uses log(f)+r²/f; ratios depend on this normalization.
- Model selection is fixed; standard DM inference should be interpreted with
  care for nested models and multiple tests.
- The raw data provider terms were not checked; verify institutional use.
- The application evaluates historical forecasts, not future market performance.

## Submission

Add the jointly written final PDF report with signed contribution and AI-use
appendices. Record the required live video walkthrough and submit it as directed
by the brief. This repository provides the code/data and a Member 4 report draft;
the group still needs to approve it, capture screenshots and sign its statements.
