"""Weibull 风速分布拟合与风资源评估测试（v0.1.13）。"""
import numpy as np
import pandas as pd
import pytest

from src import wind_model as WM
from src import synth_data as SD
from src import io_utils as IO
from src import config as C


@pytest.fixture(scope="module")
def wind_full():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    return df


def test_fit_weibull_reasonable(wind_full):
    wf = WM.fit_weibull(wind_full["wind_speed"].to_numpy())
    assert 1.0 <= wf["k"] <= 4.0         # 形状参数合理区间
    assert 4.0 <= wf["c"] <= 15.0        # 尺度参数合理区间
    assert wf["n"] == len(wind_full)


def test_fit_weibull_empty():
    wf = WM.fit_weibull(np.array([]))
    assert wf["n"] == 0
    assert np.isnan(wf["k"])


def test_wind_power_density_positive(wind_full):
    pd_wm2 = WM.wind_power_density(wind_full["wind_speed"].to_numpy())
    assert pd_wm2 > 0
    assert isinstance(pd_wm2, float)


def test_wind_power_density_empty():
    assert WM.wind_power_density(np.array([])) == 0.0


def test_weibull_energy_matches_grid_integration(wind_full):
    """积分口径一致性：quad 结果与密集网格积分偏差应 < 5%（实测≈0）。"""
    wf = WM.fit_weibull(wind_full["wind_speed"].to_numpy())
    e_quad = WM.weibull_theoretical_energy(wf["k"], wf["c"])
    v = np.linspace(0, 45, 9000)
    f = WM.stats.weibull_min.pdf(v, wf["k"], loc=0, scale=wf["c"])
    p = WM._power_curve_kw(v)
    e_grid = np.trapezoid(p * f, v) * 8760
    assert e_quad > 0
    assert abs(e_quad - e_grid) / e_grid < 0.05


def test_weibull_energy_invalid_params():
    assert WM.weibull_theoretical_energy(float("nan"), 8.0) == 0.0
    assert WM.weibull_theoretical_energy(2.0, -1.0) == 0.0


def test_summary_has_weibull_keys(wind_full):
    s = WM.evaluate_wind(wind_full)["summary"]
    assert "Weibull_k" in s and "Weibull_c" in s
    assert np.isfinite(s["Weibull_k"]) and np.isfinite(s["Weibull_c"])


def test_air_density_config():
    assert abs(C.AIR_DENSITY_DEFAULT - 1.225) < 1e-9
