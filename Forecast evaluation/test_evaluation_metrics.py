"""Sanity tests for the hand-written evaluation statistics.

    python -m pytest "Forecast evaluation/test_evaluation_metrics.py" -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluation_metrics as em  # noqa: E402

RNG = np.random.default_rng(0)


def test_losses():
    y, f = np.array([1.0, -2.0]), np.array([0.0, 0.0])
    assert em.rmse(y, f) == pytest.approx(np.sqrt(2.5))
    assert em.mae(y, f) == pytest.approx(1.5)
    with pytest.raises(ValueError):
        em.qlike(y, np.array([1.0, 0.0]))


def test_qlike_minimised_at_true_variance():
    y = RNG.standard_normal(200_000) ** 2 * 4.0   # true variance 4
    vals = {s: em.mean_qlike(y, np.full_like(y, s)) for s in (2.0, 4.0, 8.0)}
    assert min(vals, key=vals.get) == 4.0


def test_hac_lag0_is_variance():
    x = RNG.standard_normal(500)
    assert em.hac_long_run_variance(x, 0) == pytest.approx(np.var(x))


def test_dm_detects_better_forecast():
    y = RNG.standard_normal(1000)
    good, bad = y + 0.5 * RNG.standard_normal(1000), y + 1.5 * RNG.standard_normal(1000)
    r = em.diebold_mariano(em.squared_error(y, good), em.squared_error(y, bad), h=1)
    assert r["d_mean"] < 0 and r["p_two_sided"] < 0.01 and r["p_a_better"] < 0.01


def test_dm_identical_forecasts_undefined():
    l = RNG.standard_normal(300) ** 2
    assert np.isnan(em.diebold_mariano(l, l)["p_two_sided"])


def test_dm_hac_lags_at_least_h_minus_1():
    l1, l2 = RNG.standard_normal(300), RNG.standard_normal(300)
    assert em.diebold_mariano(l1, l2, h=20)["hac_lags"] == 19


def test_mincer_zarnowitz_unbiased_forecast():
    f = RNG.standard_normal(2000)
    r = em.mincer_zarnowitz(f + 0.3 * RNG.standard_normal(2000), f)
    assert r["beta"] == pytest.approx(1.0, abs=0.05) and r["p_wald"] > 0.01
    assert np.isnan(em.mincer_zarnowitz(f, np.zeros_like(f))["alpha"])


def test_pesaran_timmermann():
    y = RNG.standard_normal(1000)
    assert em.pesaran_timmermann(y, y)["p_value"] < 1e-6
    assert np.isnan(em.pesaran_timmermann(y, np.zeros_like(y))["pt_stat"])
