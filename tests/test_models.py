"""Tests for forecastlab.models and forecastlab.benchmarks (Member 2).

Run from the repository root:  python -m pytest tests/test_models.py -v
No test uses the network. Pinned values come from notebooks/03_models.ipynb;
if one fails after a deliberate change, update it and log it in docs/decisions.md.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from forecastlab import benchmarks as bm  # noqa: E402
from forecastlab import config as cfg  # noqa: E402
from forecastlab import models as md  # noqa: E402
from forecastlab.data import load_data, split_dataset  # noqa: E402


@pytest.fixture(scope="module")
def data():
    df = load_data()
    est, ev = split_dataset(df)
    return df, est, ev


# ------------------------------ benchmarks ------------------------------
def test_benchmark_values(data):
    _, est, _ = data
    r = est[cfg.EUA_RET_COL].to_numpy()
    np.testing.assert_allclose(bm.zero_mean(est, 3), 0.0)
    np.testing.assert_allclose(bm.hist_mean(est, 3), r.mean())
    np.testing.assert_allclose(bm.hist_var(est, 3), np.mean(r**2))
    np.testing.assert_allclose(bm.rolling_var(est, 3), np.mean(r[-20:] ** 2))
    s2 = np.mean(r[:20] ** 2)
    for x in r**2:
        s2 = 0.94 * s2 + 0.06 * x
    np.testing.assert_allclose(bm.ewma_var(est, 3), s2)


def test_variance_forecasts_positive_and_right_length(data):
    _, est, ev = data
    nxt = ev.iloc[0][list(cfg.REGRESSOR_LAG_COLS)]
    for f in {**bm.VARIANCE_BENCHMARKS, **md.VARIANCE_MODELS}.values():
        v = f(est, 5, nxt)
        assert v.shape == (5,) and (v > 0).all()
    for f in {**bm.RETURN_BENCHMARKS, **md.RETURN_MODELS}.values():
        m = f(est, 5, nxt)
        assert m.shape == (5,) and np.isfinite(m).all()


@pytest.mark.parametrize("bad_h", [0, -1, 1.5, True])
def test_bad_horizon_rejected(data, bad_h):
    _, est, _ = data
    with pytest.raises(ValueError):
        bm.hist_mean(est, bad_h)
    with pytest.raises(ValueError):
        md.forecast_arima(est, bad_h)


# -------------------------------- models --------------------------------
def test_ols_needs_next_regressors(data):
    _, est, _ = data
    with pytest.raises(ValueError):
        md.forecast_ols(est, 1)


def test_ols_long_horizon_equals_sample_mean(data):
    """With regressors at their training means, OLS returns the mean of y."""
    _, est, ev = data
    nxt = ev.iloc[0][list(cfg.REGRESSOR_LAG_COLS)]
    fc = md.forecast_ols(est, 3, nxt)
    np.testing.assert_allclose(fc[1:], est[cfg.EUA_RET_COL].mean(), rtol=1e-8)


def test_forecasts_use_only_training_rows(data):
    """Changing data after the origin must not change the forecast (no look-ahead)."""
    df, est, ev = data
    nxt = ev.iloc[0][list(cfg.REGRESSOR_LAG_COLS)]
    altered = df.copy()
    altered.loc[altered.index > est.index[-1], cfg.EUA_RET_COL] = 99.0
    est2 = altered.loc[est.index]
    for f in (md.forecast_ols, md.forecast_arima, md.forecast_garch):
        np.testing.assert_allclose(f(est, 2, nxt), f(est2, 2, nxt))


def test_pinned_forecasts(data):
    _, est, _ = data
    np.testing.assert_allclose(md.forecast_arima(est, 3), [0.2985, -0.1164, 0.0947], atol=1e-3)
    np.testing.assert_allclose(md.forecast_garch(est, 3), [4.620, 4.763, 4.898], atol=1e-2)


# ---------------------------- model selection ----------------------------
def test_selection_sample_ends_at_cutoff(data):
    df, _, _ = data
    sel = md.selection_sample(df)
    assert sel.index[-1] == pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF)
    assert len(sel) == 1425


def test_selection_ignores_post_cutoff_data(data):
    """Altering every row after the cutoff must not change the chosen specification."""
    df, _, _ = data
    altered = df.copy()
    altered.loc[altered.index > pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF), cfg.EUA_RET_COL] *= -3
    order, _ = md.select_arma_order(md.selection_sample(altered))
    spec, _ = md.select_garch_spec(md.selection_sample(altered))
    assert order == md.ARIMA_ORDER == (2, 0, 0)
    assert spec == (md.GARCH_O, md.GARCH_DIST) == (0, "t")


def test_selection_skips_candidates_that_fail_to_converge(data, monkeypatch):
    """If one ARMA order (here ARMA(3,3)) fails to converge, selection must still work."""
    df, _, _ = data
    real_fit = md.fit_arima

    def flaky_fit(train, order=md.ARIMA_ORDER):
        if order == (3, 0, 3):
            raise md.ModelFitError("simulated non-convergence")
        return real_fit(train, order)

    monkeypatch.setattr(md, "fit_arima", flaky_fit)
    order, tab = md.select_arma_order(md.selection_sample(df))
    assert order == (2, 0, 0)
    failed = tab[~tab["converged"]]
    assert list(zip(failed["p"], failed["q"])) == [(3, 3)]
