# EUA Forecast Arena

Interactive application comparing OLS, ARIMA and GARCH forecasts of EU carbon allowance (EUA)
futures returns and variance against naive benchmarks. Group project for FIN41660 Financial
Econometrics (UCD Smurfit Graduate Business School).

Status: the data layer (loading, cleaning, alignment, validation, exploratory analysis) is
complete and tested. The models, forecasting engine, evaluation, application and `reproduce.py`
are being built by the other members; their sections will be added here when they are ready.

## Requirements

- Python 3.14.6
- Packages in `requirements.txt` (pandas, numpy, scipy, statsmodels, matplotlib, yfinance, pytest)

## Setup

    git clone <repository URL>
    cd eua-forecast-arena
    python3.14 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

## Data

The target is the daily closing price of the EUA Yearly Futures continuous series
(Investing.com export, `data/raw/eua_yearly_futures.csv`, untouched). The sample runs from
2019-01-03 to 2026-12-01: 2,036 daily observations after the one-day lag.

| Variable | Source | Identifier |
|---|---|---|
| EUA futures (target) | Investing.com CSV | EU Carbon Permits Allowance Yearly Futures |
| Brent crude oil | FRED | `DCOILBRENTEU` |
| VIX | FRED | `VIXCLS` |
| TTF natural gas | Yahoo Finance | `TTF=F` |
| Euro STOXX 50 | Yahoo Finance | `^STOXX50E` |

Regressor prices are stored as a dated snapshot (`data/raw/regressors_snapshot.csv` with
`regressors_snapshot_meta.json`, which records the download date, sources and package versions).
Normal runs use the snapshot and need no internet access. Returns are log returns in percent,
regressors are lagged by one observation, and missing prices on EUA trading days are
forward-filled for at most 7 calendar days. Full definitions are in `docs/conventions.md` and
`docs/data_dictionary.md`.

Build the processed dataset (offline):

    PYTHONPATH=src python -m forecastlab.data

Expected output starts with `Rows: 2036 (2019-01-03 to 2026-12-01)` and a default split of
1,425 estimation rows and 611 evaluation rows (model-selection cutoff 2024-07-15).

Refresh the snapshot (the only command that uses the network; it changes the data, so agree
this with the group first):

    PYTHONPATH=src python -m forecastlab.data --refresh-snapshot

Use in code:

    from forecastlab.data import load_data, split_dataset
    df = load_data()
    estimation, evaluation = split_dataset(df)

## Tests

    python -m pytest tests/test_data.py -v

96 tests covering returns and lags, missing and stale data, snapshot integrity, evaluation
bounds, and checks against the committed data.

## Exploratory analysis

- `notebooks/01_data_source_checks.ipynb`: preliminary source checks, then the final
  reconciliation and diagnostics. The early cells download live data for the preliminary source
  checks, so they can differ if re-run later; the final sections use only the frozen snapshot
  and supersede the early numbers.
- `notebooks/02_exploratory_data_analysis.ipynb`: descriptive statistics, stylised-fact tests
  and figures, using the frozen snapshot only.

Tables are written to `outputs/tables` and figures to `outputs/figures`.

## Documentation

| File | Content |
|---|---|
| `docs/conventions.md` | Returns, sample, forecast origin, missing data, split rules, exploratory findings |
| `docs/data_dictionary.md` | Columns, units, raw files and snapshot |
| `docs/decisions.md` | Decision log (what, why, who, when) |
| `docs/AI_LOG.md` | Log of AI tool use |

## Limitations

- The EUA series is the provider's continuous futures series; how it handles contract switches is
  not documented.
- Observation dates are treated as availability dates; publication delays and data revisions are
  not modelled.
- Raw data files are included under the assignment's allowance for documented CSVs; provider terms
  were not checked.

## Repository layout

    src/forecastlab/   config.py (shared settings), data.py (data layer), further modules by Members 2-4
    data/raw/          untouched EUA CSV and the regressor snapshot with metadata
    data/processed/    modelling dataset
    notebooks/         exploratory notebooks
    tests/             automated tests
    outputs/           tables and figures
    docs/              documentation
    reproduce.py       standalone reproduction script (Member 4)