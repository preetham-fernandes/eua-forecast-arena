"""Econometric models: OLS, ARIMA and GARCH (Member 2).

Every forecast function has the same signature as the benchmarks:

    f(train, h, next_regressors=None) -> np.ndarray of length h

train : contiguous slice of load_data() output; the forecast origin is its last row.
        The model is re-estimated on `train` at every call.
next_regressors : the lag-1 regressor row of the first forecast date,
        e.g. df.loc[next_date, config.REGRESSOR_LAG_COLS]. These are returns observed
        on the origin day, so using them is not look-ahead. Only OLS uses it.

forecast_ols / forecast_arima return forecasts of eua_ret (percent).
forecast_garch returns forecasts of the variance of eua_ret (percent squared),
which are compared with eua_ret_sq.

If estimation fails or does not converge, ModelFitError is raised: the forecasting
engine should record that forecast as missing.

Specifications were chosen on the estimation window only (up to
config.MODEL_SELECTION_CUTOFF); see notebooks/03_models.ipynb and decisions D18-D21.
"""

import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from arch import arch_model
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch
from statsmodels.stats.stattools import jarque_bera
from statsmodels.tsa.arima.model import ARIMA

from . import config as cfg

# ------------------- selected specifications (D18-D20) -------------------
OLS_REGRESSORS = tuple(cfg.REGRESSOR_LAG_COLS)  # all four, chosen a priori (D18)
ARIMA_ORDER = (2, 0, 0)                         # min BIC among LB(10)-adequate orders (D19)
GARCH_O, GARCH_DIST = 0, "t"                    # GARCH(1,1)-t, min BIC of 4 candidates (D20)

# ------------------- selection and diagnostic settings -------------------
ARMA_MAX_ORDER = 3
SELECTION_LB_LAG = 10        # Ljung-Box lag used in the ARMA adequacy check
ADEQUACY_ALPHA = 0.05
LB_LAGS = (5, 10, 20)        # same lags as the EDA (D15)
ARCH_LM_LAGS = (5, 10)
GARCH_CANDIDATES = (("GARCH(1,1)-normal", 0, "normal"), ("GARCH(1,1)-t", 0, "t"),
                    ("GJR-GARCH(1,1)-normal", 1, "normal"), ("GJR-GARCH(1,1)-t", 1, "t"))


class ModelFitError(RuntimeError):
    """Estimation failed or did not converge."""


def _target(train, h=1):
    if not isinstance(h, (int, np.integer)) or isinstance(h, bool) or h < 1:
        raise ValueError(f"h must be a positive integer, got {h!r}")
    y = train[cfg.EUA_RET_COL].to_numpy(dtype="float64")
    if len(y) < 250 or not np.isfinite(y).all():
        raise ValueError("train must contain at least 250 finite returns")
    return y


def newey_west_lags(n):
    """Newey-West rule of thumb: floor(4 * (n / 100) ** (2 / 9))."""
    return int(4 * (n / 100) ** (2 / 9))


# ================================ OLS ================================
def fit_ols(train):
    """OLS of eua_ret on the lag-1 regressor returns, with HAC standard errors."""
    y = _target(train)
    X = sm.add_constant(train[list(OLS_REGRESSORS)].astype("float64"))
    return sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": newey_west_lags(len(y))})


def forecast_ols(train, h=1, next_regressors=None):
    """Step 1 uses the observed lag-1 regressors; steps 2..h use their training means
    (future regressor returns are unknown at the origin)."""
    _target(train, h)
    if next_regressors is None:
        raise ValueError("forecast_ols needs next_regressors (lag-1 regressor row of the next date)")
    b = fit_ols(train).params.to_numpy()
    x_next = np.array([next_regressors[c] for c in OLS_REGRESSORS], dtype="float64")
    X = np.tile(train[list(OLS_REGRESSORS)].mean().to_numpy(), (h, 1))
    X[0] = x_next
    return b[0] + X @ b[1:]


# =============================== ARIMA ===============================
def fit_arima(train, order=ARIMA_ORDER):
    """ARIMA(p, 0, q) with constant on eua_ret, exact MLE."""
    y = _target(train)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = ARIMA(y, order=order, trend="c").fit()
    if not (res.mle_retvals or {}).get("converged", True) or not np.isfinite(res.llf):
        raise ModelFitError(f"ARIMA{order} did not converge")
    return res


def forecast_arima(train, h=1, next_regressors=None):
    _target(train, h)
    return np.asarray(fit_arima(train).get_forecast(steps=h).predicted_mean)


# =============================== GARCH ===============================
def fit_garch(train, o=GARCH_O, dist=GARCH_DIST):
    """Constant mean + GARCH(1,1) (o=0) or GJR-GARCH(1,1) (o=1), percent units."""
    y = _target(train)
    am = arch_model(y, mean="Constant", vol="GARCH", p=1, o=o, q=1, dist=dist, rescale=False)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = am.fit(disp="off", show_warning=False)
    if res.convergence_flag != 0 or not np.isfinite(res.loglikelihood):
        raise ModelFitError(f"GARCH(o={o}, dist={dist}) did not converge")
    return res


def forecast_garch(train, h=1, next_regressors=None):
    """Conditional variance forecasts for steps 1..h (percent squared)."""
    _target(train, h)
    return fit_garch(train).forecast(horizon=h, reindex=False).variance.to_numpy()[-1]


# ========================= model selection =========================
def selection_sample(df):
    """Rows up to and including MODEL_SELECTION_CUTOFF (the only data used for selection)."""
    return df.loc[df.index <= pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF)]


def select_arma_order(train, max_order=ARMA_MAX_ORDER):
    """Lowest BIC among ARMA(p, q) whose residuals pass Ljung-Box(SELECTION_LB_LAG).

    A candidate that fails to converge is recorded (converged=False) and skipped,
    so one bad fit cannot stop the selection. Over-parameterised orders such as
    ARMA(3,3) can fail on some machines because of near-cancelling AR and MA roots.
    """
    rows = []
    for p in range(max_order + 1):
        for q in range(max_order + 1):
            try:
                res = fit_arima(train, (p, 0, q))
            except ModelFitError:
                rows.append({"p": p, "q": q, "aic": np.nan, "bic": np.nan,
                             "lb_pvalue": np.nan, "converged": False})
                continue
            lb = acorr_ljungbox(res.resid, lags=[SELECTION_LB_LAG], model_df=p + q)
            rows.append({"p": p, "q": q, "aic": res.aic, "bic": res.bic,
                         "lb_pvalue": lb["lb_pvalue"].iloc[0], "converged": True})
    tab = pd.DataFrame(rows).sort_values("bic", na_position="last").reset_index(drop=True)
    tab["adequate"] = tab["converged"] & (tab["lb_pvalue"] >= ADEQUACY_ALPHA)
    ok = tab[tab["converged"]]
    if ok.empty:
        raise ModelFitError("no ARMA candidate converged")
    best = tab[tab["adequate"]].iloc[0] if tab["adequate"].any() else ok.iloc[0]
    return (int(best["p"]), 0, int(best["q"])), tab


def select_garch_spec(train):
    """Lowest BIC among GARCH_CANDIDATES; candidates that fail to converge are skipped."""
    rows = []
    for name, o, dist in GARCH_CANDIDATES:
        try:
            res = fit_garch(train, o, dist)
        except ModelFitError:
            rows.append({"model": name, "o": o, "dist": dist, "loglik": np.nan,
                         "aic": np.nan, "bic": np.nan, "converged": False})
            continue
        rows.append({"model": name, "o": o, "dist": dist, "loglik": res.loglikelihood,
                     "aic": res.aic, "bic": res.bic, "converged": True})
    tab = pd.DataFrame(rows).sort_values("bic", na_position="last").reset_index(drop=True)
    if not tab["converged"].any():
        raise ModelFitError("no GARCH candidate converged")
    return (int(tab.loc[0, "o"]), str(tab.loc[0, "dist"])), tab


# ============================ diagnostics ============================
def residual_diagnostics(resid, model_df=0):
    """Ljung-Box on residuals and squares, ARCH-LM and Jarque-Bera (p-values)."""
    e = np.asarray(resid, dtype="float64")
    out = {}
    for L in LB_LAGS:
        out[f"LB{L}_p"] = acorr_ljungbox(e, lags=[L], model_df=model_df)["lb_pvalue"].iloc[0]
    for L in LB_LAGS:
        out[f"LBsq{L}_p"] = acorr_ljungbox(e**2, lags=[L])["lb_pvalue"].iloc[0]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        for L in ARCH_LM_LAGS:
            out[f"ARCH{L}_p"] = het_arch(e, nlags=L)[1]
    _, jb_p, skew, kurt = jarque_bera(e)
    out.update({"JB_p": jb_p, "skew": skew, "ex_kurt": kurt - 3})
    return out


RETURN_MODELS = {"ols": forecast_ols, "arima": forecast_arima}
VARIANCE_MODELS = {"garch": forecast_garch}
