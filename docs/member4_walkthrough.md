# Member 4 handover: how to run, present and understand the dashboard

## Your part in the project
Data, models and evaluation were already authored by the other members. Your
deliverable integrates those parts into a reproducible interactive interface.

- `app/streamlit_app.py`: Streamlit UI (navigation, controls, user feedback,
  charts, tables, downloads, origin audit).
- `src/forecastlab/integration.py`: shared adapter, input/cache validation,
  window bounds, evaluation, scoreboard formatting and export.
- `reproduce.py`: standalone full refit and explicit evaluation-only mode.
- `tests/test_integration.py` / `tests/test_app.py`: backend and UI verification.
- `.streamlit/config.toml`: consistent visual theme.
- `Forecast evaluation/forecast_engine.py`: only integration changes to
  initialise workers on Windows and allow non-destructive output paths.
- README, requirements, report draft, verification and AI-use records.

## Step 1: Launch
See the platform-specific README commands. The app opens at localhost:8501.
All data is loaded from the raw CSV and snapshot; don't re-download data.

## Step 2: Explain the two races
A mean forecast predicts a daily percentage return, which can be negative.
A variance forecast predicts positive risk in percentage squared, with the
squared realised return used as a noisy proxy. We do not rank these together.
A zero-return forecast means a random walk in log prices.

The default window contains 611 rows after the fixed cutoff. At h=5 it has
607 aligned forecasts because an h-step outcome must remain in the sample
and its origin must be at or after the initial estimation endpoint.

## Step 3: Run the application demo (at least three minutes)
Suggested timing, rehearse while actually running the application:

- 0:00–0:35 — Overview: data range, observation counts, separate race winners.
- 0:35–1:10 — Data explorer: change display dates, show returns and lagged predictors.
- 1:10–2:10 — Return arena: explain ranking, RMSE and MAE; note zero-return
  wins on RMSE while OLS narrowly wins on MAE. Point to OLS's loss ratio
  above one for RMSE and non-significant DM p-value. Change evaluation
  window to 300 and horizon to 5; show aligned pairs and updated table.
- 2:10–3:10 — Volatility arena: show squared return proxy, GARCH, rolling
  variance and EWMA. Return to h=1 / 611; GARCH beats rolling variance
  on QLIKE numerically, not significantly; EWMA has the lowest QLIKE.
  Explain positive cumulative benchmark-minus-model loss.
- 3:10–3:35 — Methodology and reproduction: why cached expanding forecasts
  can be evaluated instantly, how the CLI fully refits, and limitations.

Use live screen recording, not only slides. Capture screenshots for the report:
Overview, Return arena at default settings, Volatility arena at default settings,
and a changed window/horizon (show sidebar). Number and caption the screenshots
consistent with the final group report.

## Step 4: Answer common questions
- **Why cache?** At a specific origin, a fixed expanding-window fit uses the same
  history regardless of the evaluation window. Filtering targets and origins and
  recalculating the loss functions is equivalent to redoing those same fits.
- **How prevent leakage?** Orders were fixed before July 16, 2024; each origin
  trains only through that day. OLS receives the next row's already-lagged
  predictors, observed at the origin. Longer steps use training means.
- **Why 254 rows minimum at h=5?** 250+5−1; we must have 250 actual and forecast pairs.
- **Why different scoreboards?** Return and conditional variance have different
  units and targets. QLIKE is robust to a noisy variance proxy.
- **What does p=0.46 mean?** Do not reject equal expected forecast loss at 5%;
  not proof that the two models have exactly equal accuracy.
- **What does loss ratio 1.004 mean?** The model's loss is approximately 0.4%
  higher than its benchmark under the stated loss metric.
- **What does the CLI do?** Loads the same raw files, refits all models at each
  origin, computes the same scoreboards and writes CSVs. The cache option is
  explicitly a fast evaluator, not a new estimation.
- **How are failed candidates handled?** An ARIMA order that does not converge is recorded as a failed candidate and skipped during selection; the other candidates are still evaluated. The selected forecasting order remains ARIMA(2,0,0).
- **Why might refit differ slightly?** Optimizer and floating point differences
  across Python/OS/BLAS. The original frozen cache matches cache-mode app and CLI exactly.

## Step 5: Integrate on GitHub safely
This ZIP is a local integration copy, not a commit or merge on GitHub.
Ask teammates to agree which completed branch is the base. The supplied models
and evaluation branch archives were identical. In Git Bash or a terminal:

```bash
git fetch origin
git switch -c application-integration origin/models
```

Copy the integrated files from the ZIP into the checkout (preserve raw files and
existing notebooks; do not copy .venv or generated reproduction outputs).
Run the app and tests, then inspect `git status` and `git diff`.

```bash
git add app/streamlit_app.py .streamlit/config.toml .gitattributes .gitignore \
  src/forecastlab/integration.py reproduce.py requirements.txt README.md \
  "Forecast evaluation/forecast_engine.py" \
  "Forecast evaluation/outputs/forecasts/forecast_manifest.json" \
  tests/test_integration.py tests/test_app.py docs/ report/
git commit -m "Integrate EUA forecasting engine with Streamlit dashboard and reproducibility CLI"
git push -u origin application-integration
```

On Windows use one line for git add or PowerShell backtick continuations
instead of the Bash backslash. Open a PR into main after the group has merged
or confirmed the models/evaluation base. Do not overwrite or delete teammate
branches. Check the pull request diff and have all members approve the final code.
