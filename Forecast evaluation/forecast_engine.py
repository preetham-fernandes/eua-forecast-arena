"""Expanding-window out-of-sample forecasting engine (assignment part 2.3).

Design
------
* Estimation window: every row up to and including the forecast origin. The window
  starts on the first day of the sample and grows by one row at each origin
  (expanding window). Each model is RE-ESTIMATED at every origin; its specification
  (ARIMA order, GARCH type, OLS regressors) is the one fixed in
  ``forecastlab.models`` from data up to ``config.MODEL_SELECTION_CUTOFF`` only, so no
  evaluation-window data is used to choose models, orders or windows.
* Forecast origins: the last estimation day (2024-07-15) up to the second-to-last
  day of the sample. Forecasts are produced for horizons h = 1..H (H = 5 by default,
  one trading week), and kept only where the target date lies inside the sample.
* Models and benchmarks come from the registries of the models branch:
    - mean race   : ``ols``, ``arima`` vs ``zero_mean`` (random walk), ``hist_mean``
    - variance race: ``garch`` vs ``hist_var``, ``rolling_var``, ``ewma_var``
* A failed fit (``ModelFitError``) is stored as a missing forecast, never a crash.

Because the window is expanding, the forecast made for a given target date does not
depend on how long the evaluation window is. Forecasts are therefore computed once for
the longest admissible evaluation window and any shorter window is an exact subset of
them (see ``evaluate.py --evaluation-size``). This is what lets the app change the
evaluation window instantly without refitting.

Run (about 3-5 minutes on 4 cores; ARIMA is the slow model):

    python "Forecast evaluation/forecast_engine.py" --horizon 5
"""

from __future__ import annotations

import argparse
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from forecastlab import benchmarks as bm  # noqa: E402
from forecastlab import config as cfg  # noqa: E402
from forecastlab import models as md  # noqa: E402
from forecastlab.data import load_data, max_evaluation_size, split_dataset  # noqa: E402

OUT_DIR = HERE / "outputs" / "forecasts"
FORECAST_FILE = OUT_DIR / "forecasts_expanding.csv"
DEFAULT_HORIZON = 5

# race -> (forecasters, realised column)
RACES = {
    "mean": ({**md.RETURN_MODELS, **bm.RETURN_BENCHMARKS}, cfg.EUA_RET_COL),
    "variance": ({**md.VARIANCE_MODELS, **bm.VARIANCE_BENCHMARKS}, cfg.EUA_RET_SQ_COL),
}

_DF: pd.DataFrame | None = None  # initialised once in each worker (including Windows spawn)


def _init_worker(df):
    global _DF
    _DF = df


def _forecast_origin(args):
    """All models and benchmarks at one origin. Returns a list of row tuples."""
    i, H = args
    df = _DF
    train = df.iloc[: i + 1]                       # expanding window
    nxt = df.iloc[i + 1][list(cfg.REGRESSOR_LAG_COLS)]  # observed at the origin
    rows, failures = [], []
    for race, (funcs, target_col) in RACES.items():
        for name, f in funcs.items():
            try:
                path = np.asarray(f(train, H, nxt), dtype="float64")
            except md.ModelFitError:
                path = np.full(H, np.nan)
                failures.append(name)
            for h in range(1, H + 1):
                j = i + h
                if j < len(df):
                    rows.append((df.index[i], df.index[j], h, race, name,
                                 path[h - 1], df[target_col].iloc[j], len(train)))
    return rows, failures


def run(horizon: int = DEFAULT_HORIZON, processes: int | None = None,
        output_path: Path | None = FORECAST_FILE) -> pd.DataFrame:
    """Refit at every origin; output_path=None leaves the distributed cache untouched."""
    if not isinstance(horizon, int) or isinstance(horizon, bool) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if processes is not None and processes < 1:
        raise ValueError("processes must be positive")
    global _DF
    df = load_data()
    n_eval = max_evaluation_size(df)               # longest admissible window
    est, _ = split_dataset(df, evaluation_size=n_eval)
    _DF = df
    origins = range(len(est) - 1, len(df) - 1)
    print(f"Sample {df.index[0].date()} .. {df.index[-1].date()} ({len(df)} rows); "
          f"first origin {df.index[len(est) - 1].date()}, {len(origins)} origins, H = {horizon}")

    t0 = time.time()
    tasks = [(i, horizon) for i in origins]
    if processes == 1:
        results = list(map(_forecast_origin, tasks))
    else:
        with Pool(processes, initializer=_init_worker, initargs=(df,)) as pool:
            results = pool.map(_forecast_origin, tasks, chunksize=8)
    rows = [r for rs, _ in results for r in rs]
    failures = [f for _, fs in results for f in fs]
    print(f"Done in {time.time() - t0:.0f}s; convergence failures: "
          f"{pd.Series(failures).value_counts().to_dict() if failures else 'none'}")

    out = pd.DataFrame(rows, columns=["origin", "target_date", "h", "race", "model",
                                      "forecast", "actual", "n_train"])
    if output_path is not None:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(output_path, index=False, float_format="%.10g")
        print(f"Saved {len(out):,} forecasts to {output_path}")
    return out


def load_forecasts() -> pd.DataFrame:
    return pd.read_csv(FORECAST_FILE, parse_dates=["origin", "target_date"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--horizon", type=int, default=DEFAULT_HORIZON, help="maximum horizon H (default 5)")
    p.add_argument("--processes", type=int, default=None, help="worker processes (default: all cores)")
    a = p.parse_args()
    if a.horizon < 1:
        p.error("--horizon must be >= 1")
    run(a.horizon, a.processes)
