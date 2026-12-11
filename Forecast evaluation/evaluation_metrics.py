"""Forecast evaluation statistics, written from scratch (assignment part 2.4).

Every function takes plain arrays, so the same code serves the app, the report and
reproduce.py. Notation: y = realised value, f = forecast, e = y - f, T = sample size.

Loss functions
--------------
Mean race      squared error  (y - f)^2           -> RMSE = sqrt(mean(.))
               absolute error |y - f|             -> MAE  = mean(.)
Variance race  squared error on the variance, with y = r^2 the realised-variance proxy
               QLIKE          ln f + y / f
                 This is Patton's (2011) QLIKE in the form that is defined when y = 0
                 (a day with zero return). It differs from y/f - ln(y/f) - 1 only by a
                 term in y alone, so loss differentials, rankings and DM tests are
                 identical. QLIKE is robust to the noise in the r^2 proxy: the expected
                 ranking of two variance forecasts is the same as with the true variance.

Diebold-Mariano test
--------------------
d_t = L(model)_t - L(benchmark)_t,  dbar = mean(d)
DM  = dbar / sqrt( LRV / T ),  LRV = g_0 + 2 * sum_{k=1..L} (1 - k/(L+1)) g_k
g_k = autocovariance of d at lag k (Newey-West / Bartlett HAC estimator).
L   = max(h - 1, floor(4 (T/100)^(2/9))): h-step forecast errors are MA(h-1) under the
      null, and the Newey-West rule adds robustness to the volatility clustering that
      makes squared-loss differentials autocorrelated even at h = 1.
Harvey, Leybourne and Newbold (1997) small-sample correction:
DM* = DM * sqrt( (T + 1 - 2h + h(h-1)/T) / T ),  compared with Student-t(T-1).
H0: equal predictive accuracy, E[d_t] = 0. dbar < 0 means the first model is more
accurate. Two-sided p-values plus the one-sided p-value for "model beats benchmark".
"""

from __future__ import annotations

import numpy as np
from scipy import stats


# ------------------------------- losses -------------------------------
def squared_error(y, f):
    return (np.asarray(y) - np.asarray(f)) ** 2


def absolute_error(y, f):
    return np.abs(np.asarray(y) - np.asarray(f))


def qlike(y, f):
    f = np.asarray(f, dtype="float64")
    if np.any(f <= 0):
        raise ValueError("QLIKE needs strictly positive variance forecasts")
    return np.log(f) + np.asarray(y) / f


def rmse(y, f):
    return float(np.sqrt(np.mean(squared_error(y, f))))


def mae(y, f):
    return float(np.mean(absolute_error(y, f)))


def mean_qlike(y, f):
    return float(np.mean(qlike(y, f)))


# Loss name -> (per-period loss used in DM tests, summary statistic shown in tables)
LOSSES = {
    "mean": {"RMSE": (squared_error, rmse), "MAE": (absolute_error, mae)},
    "variance": {"RMSE_var": (squared_error, rmse), "QLIKE": (qlike, mean_qlike)},
}


# ------------------------------ HAC + DM ------------------------------
def newey_west_lags(T: int) -> int:
    return int(4 * (T / 100) ** (2 / 9))


def hac_long_run_variance(x, lags: int) -> float:
    """Newey-West (Bartlett kernel) long-run variance of x."""
    x = np.asarray(x, dtype="float64")
    u = x - x.mean()
    T = len(u)
    lrv = u @ u / T
    for k in range(1, lags + 1):
        lrv += 2 * (1 - k / (lags + 1)) * (u[k:] @ u[:-k]) / T
    return float(lrv)


def diebold_mariano(loss_a, loss_b, h: int = 1) -> dict:
    """DM test of equal accuracy of forecast a vs forecast b (losses per period)."""
    d = np.asarray(loss_a, dtype="float64") - np.asarray(loss_b, dtype="float64")
    T = len(d)
    lags = max(h - 1, newey_west_lags(T))
    lrv = hac_long_run_variance(d, lags)
    dbar = d.mean()
    if lrv <= 0:
        return {"T": T, "d_mean": dbar, "hac_lags": lags, "dm_stat": np.nan,
                "hln_stat": np.nan, "p_two_sided": np.nan, "p_a_better": np.nan}
    dm = dbar / np.sqrt(lrv / T)
    hln = dm * np.sqrt((T + 1 - 2 * h + h * (h - 1) / T) / T)
    p2 = 2 * stats.t.sf(abs(hln), df=T - 1)
    p_a = stats.t.cdf(hln, df=T - 1)       # H1: E[d] < 0, i.e. a more accurate
    return {"T": T, "d_mean": dbar, "hac_lags": lags, "dm_stat": dm,
            "hln_stat": hln, "p_two_sided": p2, "p_a_better": p_a}


# --------------------------- Mincer-Zarnowitz ---------------------------
def mincer_zarnowitz(y, f, h: int = 1) -> dict:
    """y_t = a + b f_t + u_t, HAC covariance; Wald test of H0: a = 0, b = 1 (unbiased,
    efficient forecast). Returns NaNs if the forecast has no variation."""
    y = np.asarray(y, dtype="float64")
    f = np.asarray(f, dtype="float64")
    T = len(y)
    if np.std(f) < 1e-12 * max(1.0, np.abs(f).mean()):
        return {"T": T, "alpha": np.nan, "beta": np.nan, "se_alpha": np.nan,
                "se_beta": np.nan, "wald": np.nan, "p_wald": np.nan, "r2": np.nan}
    X = np.column_stack([np.ones(T), f])
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    u = y - X @ b
    lags = max(h - 1, newey_west_lags(T))
    Xu = X * u[:, None]
    S = Xu.T @ Xu / T
    for k in range(1, lags + 1):
        G = Xu[k:].T @ Xu[:-k] / T
        S += (1 - k / (lags + 1)) * (G + G.T)
    V = T * XtX_inv @ S @ XtX_inv
    r = b - np.array([0.0, 1.0])
    wald = float(r @ np.linalg.solve(V, r))
    r2 = 1 - (u @ u) / np.sum((y - y.mean()) ** 2)
    return {"T": T, "alpha": b[0], "beta": b[1], "se_alpha": np.sqrt(V[0, 0]),
            "se_beta": np.sqrt(V[1, 1]), "wald": wald, "p_wald": stats.chi2.sf(wald, 2),
            "r2": r2}


# ------------------------ direction of change ------------------------
def pesaran_timmermann(y, f) -> dict:
    """Pesaran-Timmermann (1992) test of directional accuracy. H0: the sign of the
    forecast is independent of the sign of the outcome. One-sided p-value."""
    y = np.asarray(y) > 0
    fpos = np.asarray(f) > 0
    n = len(y)
    hit = float(np.mean(y == fpos))
    py, pf = y.mean(), fpos.mean()
    p_star = py * pf + (1 - py) * (1 - pf)
    v_p = p_star * (1 - p_star) / n
    v_ps = ((2 * py - 1) ** 2 * pf * (1 - pf) / n + (2 * pf - 1) ** 2 * py * (1 - py) / n
            + 4 * py * pf * (1 - py) * (1 - pf) / n**2)
    denom = v_p - v_ps
    if pf in (0.0, 1.0) or denom <= 0:
        return {"T": n, "hit_rate": hit, "share_up_forecasts": pf, "pt_stat": np.nan, "p_value": np.nan}
    pt = (hit - p_star) / np.sqrt(denom)
    return {"T": n, "hit_rate": hit, "share_up_forecasts": pf, "pt_stat": pt,
            "p_value": stats.norm.sf(pt)}
