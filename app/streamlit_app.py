"""EUA Forecast Arena — Member 4 interactive research dashboard."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from forecastlab import config as cfg
from forecastlab.data import load_eua_prices, load_data, max_evaluation_size
from forecastlab.integration import (HORIZONS, audit_origin, cache_signature, display_scoreboard,
                                     ev, experiment, load_cache, window_bounds)

st.set_page_config(page_title="EUA Forecast Arena", page_icon="🌿", layout="wide")
st.markdown("""<style>
.block-container {max-width: 1440px; padding-top: 2rem; padding-bottom: 4rem;}
[data-testid="stSidebar"] {background: #E8EEF1;}
[data-testid="stMetric"] {background: white; border: 1px solid #DCE4E8; border-radius: 12px;
padding: 16px 18px; min-height: 108px;}
[data-testid="stMetricLabel"] {color: #506774;}
h1 {letter-spacing:-.055em; font-weight:750;}
h2,h3 {letter-spacing:-.035em;}
[data-testid="stCaptionContainer"] {color:#506774;}
</style>""", unsafe_allow_html=True)

COLORS = {"actual": "#788997", "ols": "#087F73", "arima": "#2F6DB5", "garch": "#087F73",
          "zero_mean": "#9A6B17", "hist_mean": "#9C81BC", "hist_var": "#9C81BC",
          "rolling_var": "#9A6B17", "ewma_var": "#2F6DB5"}
DISPLAY = {cfg.EUA_RET_COL: "EUA return", **{s.lag_col: s.label for s in cfg.REGRESSORS}}
TABLES = cfg.PROJECT_ROOT / "outputs" / "tables"


@st.cache_data(show_spinner=False)
def get_inputs(signature):
    df = load_data()
    return df, load_cache(df), load_eua_prices().reindex(df.index)


@st.cache_data(show_spinner="Recalculating losses and statistical tests…")
def get_results(df, fc, size, horizon):
    return experiment(df, fc, size, [horizon])


def layout(fig, y_title="", x_title="", height=370):
    return fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=12, r=16, t=18, b=14),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", font=dict(color="#142B38", size=13),
        xaxis=dict(title=x_title, showgrid=False, zeroline=False),
        yaxis=dict(title=y_title, gridcolor="#E9EEF0", zerolinecolor="#D2DBDF"),
        legend=dict(orientation="h", y=1.03, yanchor="bottom", x=0),
        hovermode="x unified")


def line_chart(series, unit, name=None, color="#087F73", cutoff=False):
    fig = go.Figure(go.Scatter(x=series.index, y=series, name=name or series.name,
                               line=dict(color=color, width=1.8)))
    if cutoff:
        fig.add_vline(x=pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF).timestamp()*1000,
                      line_dash="dot", line_color="#9A6B17")
    st.plotly_chart(layout(fig, unit), width="stretch")


def csv_button(table, label, name, key, index=False):
    st.download_button(label, table.to_csv(index=index).encode("utf-8"), name,
                       mime="text/csv", key=key)


def title(kicker, heading, subtitle):
    st.caption(kicker)
    st.title(heading)
    st.write(subtitle)


def overview(df, prices, result, size, h):
    title("FIN41660  /  FINANCIAL ECONOMETRICS", "EUA Forecast Arena",
          "Can econometric models outperform simple benchmarks in Europe's carbon allowance futures market?")
    c = st.columns(4)
    c[0].metric("Daily observations", f"{len(df):,}")
    c[1].metric("Initial estimation", f"{len(df)-size:,}")
    c[2].metric("Evaluation window", f"{size:,}", "trading observations", delta_color="off")
    c[3].metric("Forecast horizon", f"{h} day{'s' if h > 1 else ''}")
    st.subheader("European carbon allowance futures")
    st.caption(f"Closing price · {df.index[0]:%d %b %Y} – {df.index[-1]:%d %b %Y} · dotted line: fixed selection cutoff")
    line_chart(prices, "EUR per allowance", "EUA closing price", cutoff=True)
    st.subheader("The two forecasting races")
    left, right = st.columns(2)
    for col, race, heading in [(left, "mean", "Return forecasts"), (right, "variance", "Variance forecasts")]:
        with col:
            with st.container(border=True):
                board = display_scoreboard(result, race, h)
                winner = board.iloc[0]
                metric = ev.HEADLINE_LOSS[race]
                st.markdown(f"### {heading}")
                st.metric(f"Lowest {metric}", winner["Model / benchmark"], f"{winner[metric]:.4f}", delta_color="off")
                st.caption(f"{winner['Pairs']} aligned forecasts · numerical winner; significance assessed separately.")
                st.dataframe(board[["Rank", "Model / benchmark", metric]].round(4), hide_index=True, width="stretch")
    st.caption("Model specifications are fixed using data through 15 July 2024. The dashboard re-evaluates genuine expanding-window forecasts; it does not select models using evaluation observations.")


def explorer(df, prices):
    title("DATA  /  FROZEN SNAPSHOT", "Explore the carbon market",
          "Inspect price history, percentage log returns and the four lagged explanatory variables.")
    start, end = st.slider("Display date range", min_value=df.index[0].date(),
                           max_value=df.index[-1].date(),
                           value=(df.index[0].date(), df.index[-1].date()), key="explore_range")
    selection = df.loc[pd.Timestamp(start):pd.Timestamp(end)]
    if len(selection) < 2:
        st.warning("Choose at least two recorded trading dates.")
        return
    a, b, c = st.columns(3)
    a.metric("Observations", len(selection))
    b.metric("Mean daily return", f"{selection.eua_ret.mean():.3f}%")
    c.metric("Daily standard deviation", f"{selection.eua_ret.std():.3f}%")
    left, right = st.columns(2)
    with left:
        st.subheader("EUA closing price")
        line_chart(prices.loc[selection.index], "EUR per allowance", "EUA")
    with right:
        st.subheader("Daily log returns")
        line_chart(selection.eua_ret, "%", "EUA return", "#2F6DB5")
    left, right = st.columns(2)
    with left:
        st.subheader("Rolling volatility")
        line_chart(df.eua_ret.rolling(20).std().loc[selection.index], "% daily", "20-observation standard deviation")
    with right:
        st.subheader("Return distribution")
        fig = go.Figure(go.Histogram(x=selection.eua_ret, nbinsx=45, marker_color="#087F73"))
        st.plotly_chart(layout(fig, "Frequency", "Daily log return (%)"), width="stretch")
    st.subheader("Explanatory variables")
    col = st.selectbox("Lagged return series", list(cfg.REGRESSOR_LAG_COLS),
                       format_func=lambda x: DISPLAY[x])
    line_chart(selection[col], "%", DISPLAY[col], "#2F6DB5")
    st.caption("Each regressor is already lagged one observation. Values shown at date t were observed on the previous EUA trading observation.")
    left, right = st.columns(2)
    x = selection[list(DISPLAY)].rename(columns=DISPLAY)
    with left:
        st.subheader("Return correlations")
        corr = x.corr()
        fig = go.Figure(go.Heatmap(z=corr, x=corr.columns, y=corr.index, zmin=-1, zmax=1,
                                   colorscale="RdBu", reversescale=True, text=corr.round(2),
                                   texttemplate="%{text}", colorbar=dict(title="r")))
        st.plotly_chart(layout(fig, height=400).update_xaxes(tickangle=-35), width="stretch")
    with right:
        st.subheader("Descriptive statistics")
        desc = x.describe().T
        desc["skew"] = x.skew()
        desc["excess kurtosis"] = x.kurt()
        st.dataframe(desc.round(3), width="stretch")
    st.caption("Explorer statistics are descriptive for the chosen display dates only; they never alter model specifications.")
    with st.expander("Data source and validation"):
        st.write(f"Missing processed cells: {df.isna().sum().sum()}; duplicate dates: {df.index.duplicated().sum()}.")
        st.dataframe(pd.DataFrame([{"Series": "EUA yearly futures", "Source": "Investing.com", "Identifier": "Continuous CSV"}] +
            [{"Series": s.label, "Source": s.source, "Identifier": s.identifier} for s in cfg.REGRESSORS]), hide_index=True)
        st.write("The original raw CSV and dated regressor snapshot are loaded offline. Regressor prices may be carried forward for at most 7 calendar days; EUA target prices are never filled.")
    with st.expander("Inspect and download processed data"):
        st.dataframe(selection, width="stretch")
        csv_button(selection, "Download selected data", "eua_data.csv", "data_csv", index=True)


def race_page(df, fc, result, size, h, race):
    mean = race == "mean"
    headline = ev.HEADLINE_LOSS[race]
    primary = ev.PRIMARY[race]
    models = ev.MODELS[race]
    names = models + ev.BENCHMARKS[race]
    w = result["_wides"][(race, h)]
    board = display_scoreboard(result, race, h)
    winner = board.iloc[0]
    unit = "Daily return (%)" if mean else "Daily variance (%²)"
    title("FORECASTING  /  " + ("CONDITIONAL MEAN" if mean else "CONDITIONAL VARIANCE"),
          "Return forecasting arena" if mean else "Volatility forecasting arena",
          "OLS and ARIMA compete with two mean benchmarks." if mean else
          "GARCH competes with three variance benchmarks; squared returns are the realised variance proxy.")
    c = st.columns(4)
    c[0].metric(f"Lowest {headline}", winner["Model / benchmark"])
    c[1].metric(f"Winning {headline}", f"{winner[headline]:.4f}")
    c[2].metric("Aligned pairs", len(w))
    c[3].metric("Horizon", f"h = {h}")
    st.caption(f"Targets: {w.index[0]:%d %b %Y} – {w.index[-1]:%d %b %Y} · {size} selected observations · {size-h+1-len(w)} common dates dropped after horizon alignment.")
    st.subheader("Scoreboard")
    st.dataframe(board.round(5), hide_index=True, width="stretch")
    st.caption(f"Ranked by {headline}; lower is better. Ratios relative to {ev.LABEL[primary]}: below 1 wins, above 1 loses. DM p-values use {headline} loss (squared error when RMSE); empty cells indicate benchmark itself or undefined test.")
    for model in models:
        row = board.loc[board["Model / benchmark"] == ev.LABEL[model]].iloc[0]
        ratio, p = row[f"{headline} ratio"], row["DM p-value"]
        verdict = ("ties" if np.isclose(ratio, 1, atol=1e-10, rtol=0)
                   else "beats" if ratio < 1 else "loses to")
        evidence = ("DM test undefined" if not np.isfinite(p) else
                    f"DM p = {p:.4f}; " + ("reject equal accuracy at 5%" if p < .05
                                          else "do not reject equal accuracy at 5%"))
        st.write(f"**{ev.LABEL[model]}** {verdict} {ev.LABEL[primary]} on {headline} "
                 f"(ratio {ratio:.4f}; {evidence}).")
    csv_button(board, "Download scoreboard", f"{race}_h{h}_scoreboard.csv", f"{race}_board")
    st.subheader("Realised values vs forecasts")
    shown = st.multiselect("Forecast series", names, default=models + [primary],
                           format_func=lambda k: ev.LABEL[k], key=f"{race}_series")
    fig = go.Figure(go.Scatter(x=w.index, y=w.actual, name="Realised return" if mean else "Squared return (proxy)",
                            line=dict(color=COLORS["actual"], width=1), opacity=0.65))
    for m in shown:
        fig.add_scatter(x=w.index, y=w[m], name=ev.LABEL[m], mode="lines",
                        line=dict(color=COLORS[m], width=2, dash="dash" if m in ev.BENCHMARKS[race] else "solid"))
    st.plotly_chart(layout(fig, unit, height=430), width="stretch")
    if not mean:
        st.caption("Linear scale preserves zero realised squared returns. GARCH predicts conditional variance, not standard deviation.")
    compare, stats, details = st.tabs(["Cumulative loss", "Statistical tests", "Model details"])
    with compare:
        lcol, rcol = st.columns(2)
        loss = lcol.selectbox("Loss function", list(ev.em.LOSSES[race]),
                              index=list(ev.em.LOSSES[race]).index(headline), key=f"{race}_loss")
        benchmark = rcol.selectbox("Compare against", ev.BENCHMARKS[race],
                                   index=ev.BENCHMARKS[race].index(primary),
                                   format_func=lambda k: ev.LABEL[k], key=f"{race}_bench")
        d = result["loss_differentials"]
        d = d[(d.race == race) & (d.h == h) & (d.loss == loss) & (d.model_b == benchmark)]
        fig = go.Figure()
        for m in models:
            md = d[d.model_a == m].sort_values("target_date")
            fig.add_scatter(x=md.target_date, y=(-md.d).cumsum(), mode="lines",
                            name=ev.LABEL[m], line=dict(color=COLORS[m], width=2.2))
        fig.add_hline(y=0, line_dash="dot", line_color="#788997")
        st.plotly_chart(layout(fig, "Cumulative benchmark − model loss"), width="stretch")
        st.caption("Above zero means the model has accumulated less loss than the chosen benchmark. RMSE comparisons accumulate squared error, not square roots.")
        ratios = result["loss_ratios"]
        ratios = ratios[(ratios.race == race) & (ratios.h == h) & (ratios.benchmark == benchmark)].copy()
        ratios["verdict"] = np.where(np.isclose(ratios.ratio, 1, atol=1e-10, rtol=0), "tie",
                                    np.where(ratios.ratio < 1, "model wins", "benchmark wins"))
        ratios["model"] = ratios.model.map(ev.LABEL)
        ratios["benchmark"] = ratios.benchmark.map(ev.LABEL)
        st.dataframe(ratios[["model","benchmark","loss","ratio","verdict"]].round(5), hide_index=True, width="stretch")
        if not mean:
            st.caption("QLIKE = log(f) + r²/f. Ratios use this specified convention; another additive normalization can change ratios but not rankings or DM differences.")
    with stats:
        dm = result["dm_tests"]
        dm = dm[(dm.race == race) & (dm.h == h)].copy()
        dm["Model A"] = dm.model_a.map(ev.LABEL)
        dm["Model B"] = dm.model_b.map(ev.LABEL)
        dm["Interpretation"] = np.where(~np.isfinite(dm.p_two_sided), "Undefined (no usable loss variation)",
            np.where(dm.p_two_sided < .05, "Reject equal accuracy", "Do not reject equal accuracy"))
        st.dataframe(dm[["Model A","Model B","loss","T","d_mean","hac_lags","hac_lrv","hln_stat","p_two_sided","Interpretation"]].round(5),
                     hide_index=True, width="stretch")
        st.caption("H₀: equal expected predictive loss. Negative mean loss differential favors A. Two-sided p < 0.05 is evidence against H₀; p ≥ 0.05 is not proof of equality. HAC variance with HLN small-sample correction.")
        csv_button(dm, "Download DM test results", f"{race}_h{h}_dm.csv", f"{race}_dm")
        loss_series = result["loss_differentials"]
        csv_button(loss_series[loss_series.race == race], "Download loss differentials",
                   f"{race}_h{h}_loss_differentials.csv", f"{race}_differentials")
        with st.expander("Supplementary statistical tests"):
            mz = result["mincer_zarnowitz"]
            if not mz.empty:
                st.write("Mincer–Zarnowitz forecast calibration (joint null: intercept 0 and slope 1)")
                st.dataframe(mz[(mz.race == race) & (mz.h == h)].round(5), hide_index=True)
            if mean:
                st.write("Pesaran–Timmermann directional accuracy")
                st.dataframe(result["direction_tests"].round(5), hide_index=True)
    with details:
        if mean:
            st.markdown("**OLS:** Four lagged log-return regressors; HAC standard errors. At h > 1 unknown regressors are replaced by training means.")
            st.markdown("**ARIMA(2,0,0):** Autoregressive model with a constant; order selected using BIC and residual adequacy before the cutoff.")
            st.markdown("**Benchmarks:** zero return (random walk in log price) and expanding historical mean.")
        else:
            st.markdown("**GARCH(1,1)-t:** Constant mean, Student-t innovations. Forecasts are conditional variance in percent squared.")
            st.markdown("**Benchmarks:** expanding historical mean of squared returns, rolling 20-observation mean of squared returns and EWMA (λ = 0.94).")
        st.caption("All model specifications were selected before the evaluation period. The default horizon represents the daily observation h trading steps ahead, not an aggregated h-day return.")
        with st.expander("Audit a forecast by refitting its origin"):
            target = st.selectbox("Target date", w.index, index=len(w)-1,
                                  format_func=lambda x: x.strftime("%d %b %Y"), key=f"{race}_audit_date")
            if st.button("Refit at this origin", key=f"{race}_audit"):
                with st.spinner("Estimating OLS, ARIMA and GARCH on the origin's training data…"):
                    audit = audit_origin(df, fc, target, h)
                st.dataframe(audit[audit.Race == race].round(7), hide_index=True)
                st.caption("Small numerical differences can occur between operating systems and optimizers. The cached dashboard results are unchanged.")
    with st.expander("Inspect aligned forecasts and errors"):
        errors = w.copy()
        for m in names:
            errors[f"error_{m}"] = w.actual - w[m]
        st.dataframe(errors, width="stretch")
        csv_button(errors, "Download aligned forecasts", f"{race}_h{h}_forecasts.csv", f"{race}_forecast", index=True)


def methodology():
    title("METHODS  /  REPRODUCIBILITY", "How the arena works",
          "A common forecasting and evaluation backend serves both the interactive app and standalone script.")
    st.markdown("""### Forecasting design
- **Data:** daily EUA log returns in percent; variance proxy = squared daily return (%²).
- **Selection:** fixed model-selection cutoff on 15 July 2024; OLS uses four lagged regressors, ARIMA(2,0,0) and GARCH(1,1)-t.
- **Expanding window:** re-estimate every model on all observations through each origin, forecast the daily observation h trading steps ahead.
- **Evaluation:** trailing evaluation window; compare models on the same realised dates within each race and horizon. At least 250 valid pairs are required.
- **Two races:** mean (RMSE, MAE) and variance (variance RMSE, QLIKE). DM tests compare per-period losses with HAC and HLN adjustment.
""")
    st.subheader("Model diagnostics")
    for filename, label in [("stationarity_tests.csv", "Stationarity tests"),
                             ("model_selection_arma.csv", "ARIMA order selection"),
                             ("model_selection_garch.csv", "GARCH selection"),
                             ("residual_diagnostics.csv", "Residual diagnostics")]:
        with st.expander(label):
            file = TABLES / filename
            if file.exists():
                st.dataframe(pd.read_csv(file), hide_index=True, width="stretch")
            else:
                st.info("Diagnostic table not present in this distribution.")
    st.subheader("Reproduce the results")
    st.code("python reproduce.py --processes 4\npython reproduce.py --use-cache --evaluation-size 300 --horizons 1 5", language="bash")
    st.write("The first command refits all models from the frozen raw files. The second explicitly evaluates the supplied forecast cache, using the same evaluator as the app.")
    st.subheader("Limitations")
    st.markdown("""- Continuous futures roll conventions are undocumented; the source series is not asserted to be roll-adjusted.
- Observation dates stand in for availability timestamps; release delays and revisions are not modelled.
- Squared daily returns are a noisy realised variance proxy; QLIKE is reported alongside variance RMSE.
- Results describe this historical evaluation period, not guaranteed future performance.
- Cached forecasts are hashed with their inputs; changing the underlying files requires a new group-approved experiment.
- Standard DM inference is interpreted cautiously for nested models and multiple comparisons.""")
    st.caption("Source and implementation details: docs/conventions.md, docs/data_dictionary.md and Forecast evaluation/README.md.")


st.sidebar.markdown("## EUA Forecast Arena")
st.sidebar.caption("Carbon markets · FIN41660")
page = st.sidebar.radio("Navigate", ["Overview", "Data explorer", "Return arena", "Volatility arena",
                                      "Methodology"], label_visibility="collapsed")
try:
    df, fc, prices = get_inputs(cache_signature())
except Exception as exc:
    st.error(f"Cannot load the frozen experiment: {exc}")
    st.info("Restore the distributed raw data and forecast files. See README for the reproduction commands.")
    st.stop()

st.sidebar.divider()
st.sidebar.subheader("Experiment settings")
h = st.sidebar.select_slider("Forecast horizon (trading steps)", options=HORIZONS, value=1)
lo, hi = window_bounds(df, h)
if hi < lo:
    st.error("Not enough available evaluation observations for this horizon.")
    st.stop()
# Adjust an already selected window when switching to a longer horizon.
if "window" not in st.session_state:
    st.session_state.window = hi
elif st.session_state.window < lo:
    st.session_state.window = lo
size = st.sidebar.slider("Evaluation window (observations)", lo, hi, key="window")
st.sidebar.caption(f"Initial estimation: {len(df)-size:,} observations\n\n"
                   f"Evaluation starts {df.index[-size]:%d %b %Y}\n\n"
                   f"Fixed selection cutoff: {cfg.MODEL_SELECTION_CUTOFF:%d %b %Y}\n\nOffline forecast cache · expanding window")
if page == "Data explorer":
    explorer(df, prices)
elif page == "Methodology":
    methodology()
else:
    try:
        result = get_results(df, fc, size, h)
        if page == "Overview":
            overview(df, prices, result, size, h)
        else:
            race_page(df, fc, result, size, h, "mean" if page == "Return arena" else "variance")
    except (ValueError, KeyError, np.linalg.LinAlgError) as exc:
        st.error(f"Unable to evaluate this setting: {exc}")
        st.info("Choose a longer evaluation window or check the forecast files.")
