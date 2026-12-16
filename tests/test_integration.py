"""Member 4 tests against the actual frozen group data and forecast grid."""
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from forecastlab.integration import (HORIZONS, audit_origin, display_scoreboard,
    experiment, load_cache, load_data, validate_forecasts, window_bounds)
from forecastlab import config as cfg


@pytest.fixture(scope="module")
def inputs():
    df = load_data()
    return df, load_cache(df)


def test_full_grid_and_sample(inputs):
    df, fc = inputs
    assert len(df) == 2036
    assert len(fc) == 24360
    assert df.index[1424] == pd.Timestamp(cfg.MODEL_SELECTION_CUTOFF)
    assert fc.forecast.isna().sum() == 0
    assert tuple(sorted(fc.h.unique())) == HORIZONS


@pytest.mark.parametrize("h,n,expected", [(1,611,611),(5,611,607),(1,250,250),(5,254,250),(3,300,298)])
def test_windows(inputs, h, n, expected):
    df, fc = inputs
    res = experiment(df, fc, n, [h])
    for race in ("mean", "variance"):
        assert len(res["_wides"][(race,h)]) == expected
        assert res["_wides"][(race,h)].index[-1] == df.index[-1]
        assert res["_wides"][(race,h)].index[0] == df.index[-n+h-1]
    dm = res["dm_tests"]
    assert (dm["T"] == expected).all()
    assert (dm["hac_lrv"] >= -1e-12).all()


@pytest.mark.parametrize("h,n", [(5,250),(1,249),(1,612),(6,611)])
def test_invalid_windows(inputs,h,n):
    with pytest.raises(ValueError):
        experiment(*inputs,n,[h])


def test_dirty_forecast_rejected(inputs):
    df, fc = inputs
    bad = fc.copy()
    bad.loc[0,"actual"] += 1
    with pytest.raises(ValueError,match="Realised values"):
        validate_forecasts(bad,df)
    bad = fc.copy()
    bad.loc[0,"n_train"] += 1
    with pytest.raises(ValueError,match="training size"):
        validate_forecasts(bad,df)
    bad = fc.copy()
    bad.loc[bad.race.eq("variance").idxmax(),"forecast"] = 0
    with pytest.raises(ValueError,match="strictly positive"):
        validate_forecasts(bad,df)
    with pytest.raises(ValueError,match="Duplicate"):
        validate_forecasts(pd.concat([fc,fc.iloc[:1]]),df)


def test_common_sample_rejects_excess_missing(inputs):
    df,fc = inputs
    broken = fc.copy()
    broken.loc[(broken.race=="mean") & (broken.model=="ols"),"forecast"] = np.nan
    with pytest.raises(ValueError,match="valid aligned forecasts"):
        experiment(df,broken,611,[1])


def test_default_metrics_match_teammate_scoreboard(inputs):
    df,fc=inputs
    new=experiment(df,fc,611,HORIZONS)["scoreboard"]
    old=pd.read_csv(ROOT/"Forecast evaluation/outputs/tables/scoreboard.csv")
    keys=["race","h","model"]
    new=new.set_index(keys).sort_index()
    old=old.set_index(keys).sort_index()
    for col in ["RMSE","MAE","RMSE_var","QLIKE","DM_p_RMSE_vs_zero_mean","DM_p_QLIKE_vs_rolling_var"]:
        np.testing.assert_allclose(new[col],old[col],atol=6e-6,rtol=1e-6,equal_nan=True)


def test_cached_reproduce_matches_app(inputs,tmp_path):
    output=tmp_path/"cli_results"
    proc=subprocess.run([sys.executable,str(ROOT/"reproduce.py"),"--use-cache","--evaluation-size","300",
                         "--horizons","1","5","--output",str(output)],cwd=tmp_path,
                        capture_output=True,text=True,timeout=120)
    assert proc.returncode==0,proc.stderr
    expected=experiment(*inputs,300,[1,5])["scoreboard"]
    pd.testing.assert_frame_equal(pd.read_csv(output/"scoreboard.csv"),expected,
                                  check_dtype=False,rtol=1e-12,atol=1e-12)
    assert (output/"loss_differentials.csv").exists()


def test_single_origin_refit(inputs):
    df,fc=inputs
    audit=audit_origin(df,fc,df.index[-1],1)
    assert len(audit)==8
    assert audit["Origin"].lt(audit["Target"]).all()
    np.testing.assert_allclose(audit["Refitted"],audit["Stored"],atol=1e-3,rtol=1e-4)
