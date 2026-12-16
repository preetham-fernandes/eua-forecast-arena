"""Reproduce the forecast arena offline, independently of Streamlit.

Default: rebuild from raw data and re-estimate every model at every origin.
--use-cache is an explicit fast evaluation-only option for matching the dashboard.
"""
from pathlib import Path
import argparse
import json
import os
import sys

# Avoid BLAS oversubscription when multiprocessing.
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from forecastlab.integration import (HORIZONS, engine, experiment, load_cache,
    load_data, max_evaluation_size, validate_forecasts, write_results, display_scoreboard, window_bounds, compare_to_cache)
from forecastlab import config as cfg


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evaluation-size", type=int, default=None)
    p.add_argument("--horizons", type=int, nargs="+", choices=HORIZONS, default=list(HORIZONS))
    p.add_argument("--processes", type=int, default=min(4, os.cpu_count() or 1))
    p.add_argument("--use-cache", action="store_true", help="evaluate distributed forecasts, without refitting")
    p.add_argument("--output", type=Path, default=ROOT / "outputs" / "reproduction")
    args = p.parse_args(argv)
    try:
        df = load_data()
        n = max_evaluation_size(df) if args.evaluation_size is None else args.evaluation_size
        hs = sorted(set(args.horizons))
        lo, hi = window_bounds(df, max(hs))
        if not lo <= n <= hi:
            raise ValueError(f"Evaluation size must be {lo}–{hi} for these horizons.")
        if args.processes < 1:
            raise ValueError("Processes must be positive.")
        print(f"Dataset: {len(df)} rows; selection cutoff: {cfg.MODEL_SELECTION_CUTOFF}")
        print(f"Evaluation window: {n} observations; horizons: {hs}")
        if args.use_cache:
            print("CACHE mode: verifying frozen data and existing forecasts, not refitting.")
            fc = load_cache(df)
        else:
            print("REFIT mode: fitting original OLS, ARIMA and GARCH functions at every origin.")
            fc = engine.run(max(hs), args.processes, output_path=None)
            # Round-trip precision matches the original forecast CSV.
            import io
            import pandas as pd
            fc = pd.read_csv(io.StringIO(fc.to_csv(index=False, float_format="%.10g")),
                             parse_dates=["origin", "target_date"])
            validate_forecasts(fc, df)
        result = experiment(df, fc, n, hs)
        write_results(result, args.output, fc)
        # Reproduce against the app's cache when it is present, but do not require
        # cached forecasts to perform a fresh offline estimation.
        if not args.use_cache:
            try:
                comparison = compare_to_cache(df, fc, result, n, hs)
                (args.output / "cache_comparison.json").write_text(json.dumps(comparison, indent=2)+"\n",
                                                                      encoding="utf-8")
                print("Fresh refit vs dashboard cache:", json.dumps(comparison))
                if not comparison["scoreboard_close_at_0.0001_absolute"]:
                    print("WARNING: scoreboard differences exceed 0.0001; investigate before submission.")
            except (ValueError, FileNotFoundError) as exc:
                print(f"Cache comparison unavailable: {exc}")
        for h in hs:
            for race in ("mean", "variance"):
                print(f"\n{race.upper()} | h={h}")
                print(display_scoreboard(result, race, h).to_string(index=False, float_format=lambda x: f"{x:.6f}"))
        print(f"\nTables and forecasts written to {args.output.resolve()}")
    except (ValueError, FileNotFoundError, OSError) as exc:
        p.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
