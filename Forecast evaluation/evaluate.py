"""Evaluate the expanding-window forecasts (assignment part 2.4).

Reads outputs/forecasts/forecasts_expanding.csv (written by forecast_engine.py) and
produces, for every race and horizon:

* losses (mean race: RMSE, MAE; variance race: RMSE on the variance, QLIKE),
* loss ratios to each benchmark (ratio > 1: the model LOSES to the benchmark),
* Diebold-Mariano tests (HAC variance, HLN correction) of each model against each
  benchmark and of OLS against ARIMA, with the loss-differential series saved,
* optional tests: Mincer-Zarnowitz regressions and the Pesaran-Timmermann
  direction-of-change test,
* a December contract-rollover check (handover note, item 7),
* figures: forecasts vs realised values, cumulative loss differentials, scoreboard.

All forecasters at a given horizon are compared on the same target dates (dates where
any forecaster failed are dropped for all), and each horizon must keep at least
config.MIN_VALID_FORECASTS pairs (decision D10).

    python "Forecast evaluation/evaluate.py"                      # default window (611 days)
    python "Forecast evaluation/evaluate.py" --evaluation-size 300 --horizons 1 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import evaluation_metrics as em  # noqa: E402
from forecast_engine import load_forecasts  # noqa: E402
from forecastlab import config as cfg  # noqa: E402
from forecastlab.data import load_data, max_evaluation_size  # noqa: E402

TABLE_DIR = HERE / "outputs" / "tables"
FIG_DIR = HERE / "outputs" / "figures"

MODELS = {"mean": ["ols", "arima"], "variance": ["garch"]}
BENCHMARKS = {"mean": ["zero_mean", "hist_mean"], "variance": ["hist_var", "rolling_var", "ewma_var"]}
# Headline ("naive") benchmark of each race used in the scoreboard and plots.
PRIMARY = {"mean": "zero_mean", "variance": "rolling_var"}
# Loss used for the headline DM test and cumulative-loss plots.
HEADLINE_LOSS = {"mean": "RMSE", "variance": "QLIKE"}

LABEL = {"ols": "OLS", "arima": "ARIMA(2,0,0)", "garch": "GARCH(1,1)-t",
         "zero_mean": "Random walk (zero return)", "hist_mean": "Historical mean",
         "hist_var": "Historical variance", "rolling_var": "Rolling 20-day variance",
         "ewma_var": "EWMA (0.94)"}
# Fixed colour per entity (dataviz reference palette, categorical slots 1-3).
COLOR = {"ols": "#257de0", "arima": "#f47230", "garch": "#00b894"}
INK, MUTED, GRID = "#1f1f1f", "#8a8a8a", "#e6e6e6"


# --------------------------------------------------------------------------- #
def select_window(fc: pd.DataFrame, df: pd.DataFrame, evaluation_size: int | None) -> pd.DataFrame:
    """Keep forecasts whose target date lies in the evaluation window (the last
    evaluation_size rows). With an expanding window this is an exact subset."""
    n_max = max_evaluation_size(df)
    n = n_max if evaluation_size is None else evaluation_size
    if not cfg.MIN_VALID_FORECASTS <= n <= n_max:
        raise ValueError(f"evaluation size must be between {cfg.MIN_VALID_FORECASTS} and {n_max}")
    first_target = df.index[len(df) - n]
    last_est = df.index[len(df) - n - 1]
    return fc[(fc["target_date"] >= first_target) & (fc["origin"] >= last_est)]


def aligned(fc: pd.DataFrame, race: str, h: int) -> pd.DataFrame:
    """Wide table (index target_date) of forecasts + actual on a common sample."""
    sub = fc[(fc["race"] == race) & (fc["h"] == h)]
    wide = sub.pivot(index="target_date", columns="model", values="forecast")
    wide = wide[MODELS[race] + BENCHMARKS[race]]
    wide["actual"] = sub.groupby("target_date")["actual"].first()
    wide = wide.dropna()
    if len(wide) < cfg.MIN_VALID_FORECASTS:
        raise ValueError(f"{race} race, h={h}: only {len(wide)} valid aligned forecasts "
                         f"(< {cfg.MIN_VALID_FORECASTS})")
    return wide


# --------------------------------------------------------------------------- #
def evaluate(fc: pd.DataFrame, horizons) -> dict[str, pd.DataFrame]:
    score, ratios, dm, mz, pt, dec, lossdiff = [], [], [], [], [], [], []
    wides = {}
    for race in ("mean", "variance"):
        for h in horizons:
            w = aligned(fc, race, h)
            wides[(race, h)] = w
            y = w["actual"].to_numpy()
            names = MODELS[race] + BENCHMARKS[race]
            losses = {ln: {m: lf(y, w[m].to_numpy()) for m in names}
                      for ln, (lf, _) in em.LOSSES[race].items()}
            summary = {ln: {m: sf(y, w[m].to_numpy()) for m in names}
                       for ln, (_, sf) in em.LOSSES[race].items()}

            # Losses and ratios
            for m in names:
                row = {"race": race, "h": h, "model": m, "label": LABEL[m],
                       "type": "model" if m in MODELS[race] else "benchmark", "n": len(w)}
                for ln in summary:
                    row[ln] = summary[ln][m]
                    row[f"{ln}_ratio_vs_{PRIMARY[race]}"] = summary[ln][m] / summary[ln][PRIMARY[race]]
                if m != PRIMARY[race]:
                    hl = HEADLINE_LOSS[race]
                    r = em.diebold_mariano(losses[hl][m], losses[hl][PRIMARY[race]], h)
                    row[f"DM_{hl}_vs_{PRIMARY[race]}"] = r["hln_stat"]
                    row[f"DM_p_{hl}_vs_{PRIMARY[race]}"] = r["p_two_sided"]
                score.append(row)
            for m in MODELS[race]:
                for b in BENCHMARKS[race]:
                    for ln in summary:
                        ratios.append({"race": race, "h": h, "model": m, "benchmark": b,
                                       "loss": ln, "ratio": summary[ln][m] / summary[ln][b],
                                       "verdict": "model wins" if summary[ln][m] < summary[ln][b]
                                       else "benchmark wins"})

            # DM tests: every model vs every benchmark, and the two mean models
            pairs = [(m, b) for m in MODELS[race] for b in BENCHMARKS[race]]
            if race == "mean":
                pairs.append(("ols", "arima"))
            for a, b in pairs:
                for ln in losses:
                    r = em.diebold_mariano(losses[ln][a], losses[ln][b], h)
                    dm.append({"race": race, "h": h, "model_a": a, "model_b": b, "loss": ln, **r,
                               "conclusion": _dm_text(a, b, r)})
                    lossdiff.append(pd.DataFrame({
                        "target_date": w.index, "race": race, "h": h, "model_a": a, "model_b": b,
                        "loss": ln, "d": losses[ln][a] - losses[ln][b]}))

            # Mincer-Zarnowitz for every non-constant forecast
            for m in names:
                r = em.mincer_zarnowitz(y, w[m].to_numpy(), h)
                if np.isfinite(r["alpha"]):
                    mz.append({"race": race, "h": h, "model": m, **r})

            # Direction-of-change (mean race only; forecasts with a varying sign)
            if race == "mean":
                for m in names:
                    r = em.pesaran_timmermann(y, w[m].to_numpy())
                    pt.append({"h": h, "model": m, **r})

            # December rollover check: losses in December vs other months
            is_dec = w.index.month == 12
            hl = HEADLINE_LOSS[race]
            for m in names:
                l = losses[hl][m]
                dec.append({"race": race, "h": h, "model": m,
                            "loss": "squared error" if race == "mean" else "QLIKE",
                            "n_december": int(is_dec.sum()),
                            "mean_loss_december": l[is_dec].mean(),
                            "mean_loss_other_months": l[~is_dec].mean()})

    return {"scoreboard": pd.DataFrame(score), "loss_ratios": pd.DataFrame(ratios),
            "dm_tests": pd.DataFrame(dm), "mincer_zarnowitz": pd.DataFrame(mz),
            "direction_tests": pd.DataFrame(pt), "december_check": pd.DataFrame(dec),
            "loss_differentials": pd.concat(lossdiff, ignore_index=True), "_wides": wides}


def _dm_text(a, b, r, alpha=0.05):
    if not np.isfinite(r["p_two_sided"]):
        return "identical forecasts (test undefined)" if abs(r["d_mean"]) < 1e-12 else "undefined"
    better = a if r["d_mean"] < 0 else b
    sig = "significant" if r["p_two_sided"] < alpha else "not significant"
    return f"{better} more accurate ({sig} at 5%)"


# ------------------------------- figures -------------------------------
def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK, labelsize=8)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_forecasts(wides, num):
    w = wides[("mean", 1)]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(w.index, w["actual"], color=MUTED, lw=0.8, alpha=0.7, label="Realised return")
    for m in MODELS["mean"]:
        ax.plot(w.index, w[m], color=COLOR[m], lw=2, label=LABEL[m])
    ax.axhline(0, color=INK, lw=1, ls="--", label=LABEL["zero_mean"])
    ax.set_ylabel("Daily EUA return (%)", color=INK)
    ax.set_title(f"Figure {num}. One-day-ahead return forecasts vs realised returns "
                 "(expanding window)", loc="left", fontsize=10, color=INK)
    _style(ax)
    ax.legend(frameon=False, fontsize=8, ncol=4, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig{num}_mean_forecasts_vs_realised_h1.png", dpi=150)
    plt.close(fig)

    w = wides[("variance", 1)]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.plot(w.index, w["actual"], color=MUTED, lw=0.8, alpha=0.6, label="Realised variance proxy (r²)")
    ax.plot(w.index, w["garch"], color=COLOR["garch"], lw=2, label=LABEL["garch"])
    ax.plot(w.index, w[PRIMARY["variance"]], color=INK, lw=1.2, ls="--", label=LABEL[PRIMARY["variance"]])
    ax.set_yscale("log")
    ax.set_ylabel("Variance (%², log scale)", color=INK)
    ax.set_title(f"Figure {num + 1}. One-day-ahead variance forecasts vs squared returns "
                 "(expanding window)", loc="left", fontsize=10, color=INK)
    _style(ax)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig{num + 1}_variance_forecasts_vs_realised_h1.png", dpi=150)
    plt.close(fig)


def fig_cumulative(wides, horizons, num):
    """Cumulative loss differential sum(L_benchmark - L_model): rising = model winning."""
    hs = [h for h in (1, max(horizons)) if h in horizons]
    hs = sorted(set(hs))
    for k, race in enumerate(("mean", "variance")):
        lf = em.LOSSES[race][HEADLINE_LOSS[race]][0]
        b = PRIMARY[race]
        fig, axes = plt.subplots(1, len(hs), figsize=(5.6 * len(hs), 3.8), squeeze=False)
        for ax, h in zip(axes[0], hs):
            w = wides[(race, h)]
            y = w["actual"].to_numpy()
            for m in MODELS[race]:
                c = np.cumsum(lf(y, w[b].to_numpy()) - lf(y, w[m].to_numpy()))
                ax.plot(w.index, c, color=COLOR[m], lw=2, label=LABEL[m])
            ax.axhline(0, color=INK, lw=1)
            ax.set_title(f"h = {h}", loc="left", fontsize=9, color=INK)
            _style(ax)
            ax.tick_params(axis="x", rotation=30)
        loss_name = "squared error" if race == "mean" else "QLIKE"
        axes[0][0].set_ylabel(f"Cumulative {loss_name}\n(benchmark − model)", color=INK, fontsize=8)
        axes[0][0].legend(frameon=False, fontsize=8, loc="lower left")
        fig.suptitle(f"Figure {num + k}. Who is winning over time? {race.capitalize()} race vs "
                     f"{LABEL[b].lower()} (above 0 = model ahead)", x=0.01, ha="left", fontsize=10, color=INK)
        fig.tight_layout()
        fig.savefig(FIG_DIR / f"fig{num + k}_cumulative_loss_diff_{race}.png", dpi=150)
        plt.close(fig)


def fig_scoreboard(score, num):
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
    for ax, race in zip(axes, ("mean", "variance")):
        hl = HEADLINE_LOSS[race]
        col = f"{hl}_ratio_vs_{PRIMARY[race]}"
        s = score[(score["race"] == race) & (score["model"].isin(MODELS[race]))]
        for m in MODELS[race]:
            sm = s[s["model"] == m]
            ax.plot(sm["h"], sm[col], color=COLOR[m], lw=2, marker="o", ms=7,
                    mec="white", mew=1.5, label=LABEL[m])
            p = sm[f"DM_p_{hl}_vs_{PRIMARY[race]}"].to_numpy()
            for x, yv, pv in zip(sm["h"], sm[col], p):
                if pv < 0.05:
                    ax.annotate("*", (x, yv), xytext=(0, 5), textcoords="offset points",
                                ha="center", fontsize=11, color=INK)
        ax.axhline(1, color=INK, lw=1, ls="--")
        ax.set_xticks(sorted(s["h"].unique()))
        ax.set_xlabel("Forecast horizon (days)", color=INK, fontsize=8)
        ax.set_ylabel(f"{hl} ratio vs {LABEL[PRIMARY[race]].lower()}", color=INK, fontsize=8)
        ax.set_title(f"{race.capitalize()} race (below 1 = beats benchmark)", loc="left", fontsize=9, color=INK)
        _style(ax)
        ax.legend(frameon=False, fontsize=8)
    fig.suptitle(f"Figure {num}. Scoreboard: loss ratios by horizon (* = DM test significant at 5%)",
                 x=0.01, ha="left", fontsize=10, color=INK)
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"fig{num}_scoreboard_loss_ratios.png", dpi=150)
    plt.close(fig)


# ------------------------------- summary -------------------------------
def _md(t: pd.DataFrame) -> str:
    """Markdown table without the optional 'tabulate' dependency."""
    def f(v):
        return f"{v:.4f}" if isinstance(v, (float, np.floating)) else str(v)
    rows = ["| " + " | ".join(map(str, t.columns)) + " |", "|" + "---|" * len(t.columns)]
    rows += ["| " + " | ".join(f(v) for v in r) + " |" for r in t.itertuples(index=False)]
    return "\n".join(rows)


def write_summary(res, eval_n, horizons):
    sc, dm = res["scoreboard"], res["dm_tests"]
    w1 = res["_wides"][("mean", 1)]
    lines = ["# Forecast evaluation summary (expanding window)", "",
             f"Evaluation window: {eval_n} trading days, target dates "
             f"{w1.index[0].date()} to {w1.index[-1].date()}. Horizons: {', '.join(map(str, horizons))}.",
             "Models are re-estimated at every forecast origin on all data up to the origin.",
             f"Headline benchmarks: {LABEL[PRIMARY['mean']]} (mean race), "
             f"{LABEL[PRIMARY['variance']]} (variance race). Ratios > 1 mean the model loses.", ""]
    for race in ("mean", "variance"):
        hl = HEADLINE_LOSS[race]
        lines += [f"## {race.capitalize()} race", ""]
        cols = ["h", "label", "n"] + list(em.LOSSES[race]) + \
               [f"{ln}_ratio_vs_{PRIMARY[race]}" for ln in em.LOSSES[race]] + \
               [f"DM_{hl}_vs_{PRIMARY[race]}", f"DM_p_{hl}_vs_{PRIMARY[race]}"]
        t = sc[sc["race"] == race][cols]
        lines += [_md(t), ""]
        d = dm[(dm["race"] == race) & (dm["loss"] == hl)]
        lines += [f"Diebold-Mariano tests ({hl} loss, HLN-corrected, HAC variance):", "",
                  _md(d[["h", "model_a", "model_b", "d_mean", "hln_stat", "p_two_sided", "conclusion"]]), ""]
    (HERE / "outputs" / "summary.md").write_text("\n".join(lines))


# --------------------------------------------------------------------------- #
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--evaluation-size", type=int, default=None,
                   help="number of evaluation days (default: all days after the selection cutoff)")
    p.add_argument("--horizons", type=int, nargs="+", default=None,
                   help="horizons to evaluate (default: all in the forecast file)")
    a = p.parse_args(argv)

    df = load_data()
    fc = load_forecasts()
    horizons = sorted(a.horizons or fc["h"].unique().tolist())
    missing = set(horizons) - set(fc["h"].unique())
    if missing:
        p.error(f"horizons {sorted(missing)} not in the forecast file; rerun forecast_engine.py --horizon")
    fc = select_window(fc, df, a.evaluation_size)
    eval_n = a.evaluation_size or max_evaluation_size(df)

    res = evaluate(fc, horizons)
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    for name, t in res.items():
        if not name.startswith("_"):
            t.to_csv(TABLE_DIR / f"{name}.csv", index=False, float_format="%.6g")
    fig_forecasts(res["_wides"], 10)
    fig_cumulative(res["_wides"], horizons, 12)
    fig_scoreboard(res["scoreboard"], 14)
    write_summary(res, eval_n, horizons)

    pd.set_option("display.width", 200, "display.max_columns", 20)
    print((HERE / "outputs" / "summary.md").read_text())


if __name__ == "__main__":
    main()
