"""Member 4: shared bridge between the dashboard, CLI and completed backend.

The original evaluator remains the source of all reported losses and tests.
The cache contains genuine expanding-window forecasts, not in-sample fits.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg
from .data import load_data, max_evaluation_size

EVAL_DIR = cfg.PROJECT_ROOT / "Forecast evaluation"
sys.path.insert(0, str(EVAL_DIR))
import evaluate as ev  # noqa: E402
import forecast_engine as engine  # noqa: E402

CACHE = engine.FORECAST_FILE
MANIFEST = CACHE.with_name("forecast_manifest.json")
HORIZONS = tuple(range(1, engine.DEFAULT_HORIZON + 1))
SOURCE_FILES = [
    cfg.EUA_RAW_PATH, cfg.REGRESSOR_SNAPSHOT_PATH, cfg.REGRESSOR_SNAPSHOT_META_PATH,
    *[cfg.PROJECT_ROOT / "src" / "forecastlab" / f for f in
      ("config.py", "data.py", "models.py", "benchmarks.py")],
    EVAL_DIR / "forecast_engine.py",
]


def fingerprint(path: Path) -> str:
    content = path.read_bytes()
    if path.name == "forecast_engine.py":
        content = content.replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()


def cache_signature() -> dict:
    """Hash inputs and cache bytes; no claim that a hash authenticates authorship."""
    #return {str(p.relative_to(cfg.PROJECT_ROOT)): fingerprint(p)
    return {p.relative_to(cfg.PROJECT_ROOT).as_posix(): fingerprint(p)
            for p in [*SOURCE_FILES, CACHE]}


def load_cache(df: pd.DataFrame) -> pd.DataFrame:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if cache_signature() != manifest["sha256"]:
        raise ValueError("Frozen inputs or forecast cache changed. Restore the distributed files "
                         "or agree on a new forecast run and manifest with the group.")
    fc = engine.load_forecasts()
    validate_forecasts(fc, df)
    return fc


def validate_forecasts(fc: pd.DataFrame, df: pd.DataFrame) -> None:
    required = {"origin", "target_date", "h", "race", "model", "forecast", "actual", "n_train"}
    if set(fc.columns) != required or fc.empty:
        raise ValueError("Unexpected forecast CSV schema or empty file.")
    if fc[["origin", "target_date", "h", "race", "model"]].isna().any().any():
        raise ValueError("Missing forecast keys.")
    if fc.duplicated(["target_date", "h", "race", "model"]).any():
        raise ValueError("Duplicate forecast keys.")
    if not fc["h"].isin(HORIZONS).all():
        raise ValueError("Unsupported forecast horizon.")
    origin = df.index.get_indexer(fc["origin"])
    target = df.index.get_indexer(fc["target_date"])
    if (origin < 0).any() or (target < 0).any():
        raise ValueError("Forecast dates outside the dataset.")
    if not ((target - origin) == fc["h"].to_numpy()).all():
        raise ValueError("Incorrect origin-to-target horizon.")
    if not (fc["n_train"].to_numpy() == origin + 1).all():
        raise ValueError("Incorrect expanding training size.")
    if (fc["origin"] < pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF)).any():
        raise ValueError("Forecast origin before model-selection cutoff.")
    if not fc["race"].isin(ev.MODELS).all():
        raise ValueError("Unexpected forecast race.")
    if np.isinf(fc["forecast"]).any() or not np.isfinite(fc["actual"]).all():
        raise ValueError("Infinite forecasts or nonfinite realised observations.")
    for race, col in [("mean", cfg.EUA_RET_COL), ("variance", cfg.EUA_RET_SQ_COL)]:
        sub = fc[fc["race"] == race]
        expected = set(ev.MODELS[race] + ev.BENCHMARKS[race])
        if set(sub["model"]) != expected:
            raise ValueError(f"Incorrect models for {race} race.")
        if not np.allclose(sub["actual"], df.loc[sub["target_date"], col], rtol=1e-8, atol=1e-8):
            raise ValueError("Realised values do not match frozen data.")
        if race == "variance" and (sub["forecast"].dropna() <= 0).any():
            raise ValueError("Variance forecasts must be strictly positive.")
        for h in sorted(fc["h"].unique()):
            actual_n = len(sub[sub["h"] == h])
            expected_n = (max_evaluation_size(df) - h + 1) * len(expected)
            if actual_n != expected_n:
                raise ValueError(f"Incomplete forecast grid for {race}, horizon {h}.")


def window_bounds(df: pd.DataFrame, horizon: int) -> tuple[int, int]:
    if isinstance(horizon, bool) or horizon not in HORIZONS:
        raise ValueError(f"Horizon must be one of {HORIZONS}.")
    # h-step targets lose h-1 rows when the first permissible origin is fixed.
    return cfg.MIN_VALID_FORECASTS + horizon - 1, max_evaluation_size(df)


def experiment(df: pd.DataFrame, fc: pd.DataFrame, evaluation_size: int, horizons) -> dict:
    """Evaluate trailing windows with a common aligned sample for each race/horizon."""
    hs = tuple(sorted(set(horizons)))
    if not hs:
        raise ValueError("Select at least one horizon.")
    if isinstance(evaluation_size, bool) or not isinstance(evaluation_size, (int, np.integer)):
        raise ValueError("Evaluation length must be an integer.")
    for h in hs:
        lo, hi = window_bounds(df, h)
        if not lo <= evaluation_size <= hi:
            raise ValueError(f"For h={h}, choose {lo}–{hi} evaluation observations.")
        if h not in fc["h"].unique():
            raise ValueError(f"No cached forecasts for h={h}; regenerate forecasts.")
    selected = ev.select_window(fc, df, evaluation_size)
    # This calls Member 3's evaluator, including its common-date alignment and 250-pair check.
    result = ev.evaluate(selected, hs)
    ratios = result["loss_ratios"]
    ratios.loc[np.isclose(ratios["ratio"], 1.0, atol=1e-10, rtol=0), "verdict"] = "tie"
    # Expose the HAC long-run variance already used internally by the DM statistic.
    # This calls the original evaluator's HAC implementation; it is not a new test.
    keys = ["race", "h", "model_a", "model_b", "loss"]
    diffs = result["loss_differentials"].groupby(keys, sort=False)
    result["dm_tests"]["hac_lrv"] = [
        ev.em.hac_long_run_variance(diffs.get_group(tuple(getattr(r, k) for k in keys))
                                   .sort_values("target_date")["d"].to_numpy(), r.hac_lags)
        for r in result["dm_tests"].itertuples(index=False)
    ]
    return result


def display_scoreboard(result: dict, race: str, h: int) -> pd.DataFrame:
    """Select only compatible race-specific metrics; keep exact numeric values."""
    score = result["scoreboard"]
    score = score[(score.race == race) & (score.h == h)].copy()
    headline = ev.HEADLINE_LOSS[race]
    primary = ev.PRIMARY[race]
    columns = ["label", "type", "n", *ev.em.LOSSES[race],
               *[f"{loss}_ratio_vs_{primary}" for loss in ev.em.LOSSES[race]],
               f"DM_p_{headline}_vs_{primary}"]
    score = score.sort_values(headline, kind="stable")[columns]
    score.insert(0, "Rank", score[headline].rank(method="min").astype(int))
    return score.rename(columns={"label": "Model / benchmark", "type": "Type", "n": "Pairs",
        **{f"{loss}_ratio_vs_{primary}": f"{loss} ratio" for loss in ev.em.LOSSES[race]},
        f"DM_p_{headline}_vs_{primary}": "DM p-value"}).reset_index(drop=True)


def audit_origin(df: pd.DataFrame, fc: pd.DataFrame, target_date, h: int) -> pd.DataFrame:
    """Refit every existing forecaster for one selected target; never use future outcomes."""
    j = df.index.get_loc(pd.Timestamp(target_date))
    i = j - h
    if i < 0 or df.index[i] < pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF):
        raise ValueError("Origin precedes selection cutoff.")
    train = df.iloc[:i + 1]
    nxt = df.iloc[i + 1][list(cfg.REGRESSOR_LAG_COLS)]
    rows = []
    for race, (funcs, _) in engine.RACES.items():
        for model, f in funcs.items():
            stored = fc[(fc.target_date == df.index[j]) & (fc.h == h) &
                        (fc.race == race) & (fc.model == model)].forecast.iloc[0]
            try:
                fresh = f(train, h, nxt)[h - 1]
            except engine.md.ModelFitError:
                fresh = np.nan
            rows.append({"Race": race, "Model": ev.LABEL[model], "Origin": df.index[i],
                         "Target": df.index[j], "Stored": stored, "Refitted": fresh,
                         "Difference": fresh - stored})
    return pd.DataFrame(rows)


def write_results(result: dict, output: Path, fc: pd.DataFrame) -> None:
    """Persist the same exact results used by the app, without touching teammates' outputs."""
    output.mkdir(parents=True, exist_ok=True)
    fc.to_csv(output / "forecasts.csv", index=False, float_format="%.10g")
    for name, table in result.items():
        if not name.startswith("_"):
            table.to_csv(output / f"{name}.csv", index=False)
    for (race, h), wide in result["_wides"].items():
        wide.to_csv(output / f"aligned_{race}_h{h}.csv")


def compare_to_cache(df: pd.DataFrame, fc: pd.DataFrame, result: dict, size: int, horizons) -> dict:
    """Compare refit metrics to dashboard's verified cache, allowing optimizer rounding."""
    cached = load_cache(df)
    cached_results = experiment(df, cached, size, horizons)
    keys = ["race", "h", "model"]
    a = result["scoreboard"].set_index(keys).sort_index()
    b = cached_results["scoreboard"].set_index(keys).sort_index()
    cols = ["RMSE", "MAE", "RMSE_var", "QLIKE",
            "DM_p_RMSE_vs_zero_mean", "DM_p_QLIKE_vs_rolling_var"]
    metrics = {}
    for c in cols:
        delta = (a[c] - b[c]).abs()
        metrics[c] = float(delta.max()) if delta.notna().any() else None
    joined = fc.merge(cached, on=["origin", "target_date", "h", "race", "model"],
                      suffixes=("_refit", "_cache"), validate="one_to_one")
    differences = (joined.forecast_refit - joined.forecast_cache).abs()
    result = {"max_absolute_forecast_difference": float(differences.max()),
              "missing_refit": int(joined.forecast_refit.isna().sum()),
              "missing_cache": int(joined.forecast_cache.isna().sum()),
              "max_absolute_scoreboard_differences": metrics,
              "scoreboard_close_at_0.0001_absolute": bool(all(
                  np.allclose(a[c], b[c], atol=1e-4, rtol=0, equal_nan=True) for c in cols))}
    return result
