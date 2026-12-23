"""Weibull 理论容量因子对标测试（v0.1.21）。"""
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


def test_capacity_factor_gap_keys(wind_full):
    g = WM.capacity_factor_gap(wind_full["wind_speed"], wind_full["power_kw"])
    assert set(g.keys()) == {"cf_theoretical", "cf_actual", "gap", "gap_ratio"}


def test_cf_theoretical_ge_actual(wind_full):
    """理论 CF（无损失）应≥实际 CF（含停机/限电/欠性能等损失）。"""
    g = WM.capacity_factor_gap(wind_full["wind_speed"], wind_full["power_kw"])
    assert g["cf_theoretical"] > 0
    assert g["cf_actual"] > 0
    assert g["gap"] >= -0.01   # 允许极小数值误差，理论不应明显低于实际


def test_cf_range_sane(wind_full):
    g = WM.capacity_factor_gap(wind_full["wind_speed"], wind_full["power_kw"])
    assert 0.0 < g["cf_actual"] < 1.0
    assert 0.0 <= g["gap_ratio"] < 1.0


def test_capacity_factor_gap_empty():
    g = WM.capacity_factor_gap(np.array([]), np.array([]))
    assert g["cf_theoretical"] == 0.0 or np.isnan(g["cf_theoretical"])
    assert g["cf_actual"] == 0.0


def test_summary_has_cf_gap_keys(wind_full):
    s = WM.evaluate_wind(wind_full)["summary"]
    assert "理论容量因子" in s and "容量因子差距" in s
    assert 0.0 < s["理论容量因子"] < 1.0


def test_weibull_energy_unchanged_equivalence(wind_full):
    """重构后 weibull_theoretical_energy 仍与网格积分一致（回归）。"""
    wf = WM.fit_weibull(wind_full["wind_speed"].to_numpy())
    e_quad = WM.weibull_theoretical_energy(wf["k"], wf["c"])
    v = np.linspace(0, 45, 9000)
    f = WM.stats.weibull_min.pdf(v, wf["k"], loc=0, scale=wf["c"])
    e_grid = np.trapezoid(WM._power_curve_kw(v) * f, v) * 8760
    assert abs(e_quad - e_grid) / e_grid < 0.01
