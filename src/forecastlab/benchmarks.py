"""Naive benchmarks for return and variance forecasting (Member 2).

Every forecaster in this project (benchmarks here, models in models.py) has the
same signature, so the forecasting engine (Member 3) can call them all alike:

    f(train, h, next_regressors=None) -> np.ndarray of length h

train : contiguous slice of load_data() output; the forecast origin is its last row.
h     : forecast horizon (positive integer).
next_regressors : only used by OLS; accepted and ignored here.

Return benchmarks forecast eua_ret (percent).
Variance benchmarks forecast eua_ret_sq (percent squared). They average squared
returns, not demeaned ones, so they forecast exactly the evaluation proxy and
are always positive, which QLIKE requires (decision D21).
All benchmark forecasts are flat over the horizon.
"""

import numpy as np

from . import config as cfg

ROLLING_WINDOW = 20   # trading days; same window as the EDA rolling volatility (D15)
EWMA_LAMBDA = 0.94    # RiskMetrics daily decay factor


def _returns(train, h):
    """Check the inputs and return the EUA returns of the training window."""
    if not isinstance(h, (int, np.integer)) or isinstance(h, bool) or h < 1:
        raise ValueError(f"h must be a positive integer, got {h!r}")
    r = train[cfg.EUA_RET_COL].to_numpy(dtype="float64")
    if len(r) < ROLLING_WINDOW or not np.isfinite(r).all():
        raise ValueError("train must contain at least 20 finite returns")
    return r


# ----------------------------- return benchmarks -----------------------------
def zero_mean(train, h=1, next_regressors=None):
    """Random walk in log prices: expected return is zero."""
    _returns(train, h)
    return np.zeros(h)


def hist_mean(train, h=1, next_regressors=None):
    """Mean return of the training window."""
    r = _returns(train, h)
    return np.full(h, r.mean())


# ---------------------------- variance benchmarks ----------------------------
def hist_var(train, h=1, next_regressors=None):
    """Mean squared return of the training window."""
    r = _returns(train, h)
    return np.full(h, np.mean(r**2))


def rolling_var(train, h=1, next_regressors=None):
    """Mean squared return of the last ROLLING_WINDOW days."""
    r = _returns(train, h)
    return np.full(h, np.mean(r[-ROLLING_WINDOW:] ** 2))


def ewma_var(train, h=1, next_regressors=None):
    """RiskMetrics EWMA: s2 = lambda * s2 + (1 - lambda) * r^2, run through the window.

    Started at the mean squared return of the first ROLLING_WINDOW days.
    """
    r = _returns(train, h)
    sq = r**2
    s2 = sq[:ROLLING_WINDOW].mean()
    for x in sq:
        s2 = EWMA_LAMBDA * s2 + (1 - EWMA_LAMBDA) * x
    return np.full(h, s2)


RETURN_BENCHMARKS = {"zero_mean": zero_mean, "hist_mean": hist_mean}
VARIANCE_BENCHMARKS = {"hist_var": hist_var, "rolling_var": rolling_var, "ewma_var": ewma_var}
