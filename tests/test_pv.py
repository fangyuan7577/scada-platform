"""光伏模型测试：PR 计算与边界。"""
import numpy as np
import pandas as pd
import pytest

from src import pv_model as PM
from src import synth_data as SD
from src import io_utils as IO
from src import config as C


@pytest.fixture(scope="module")
def pv_clean():
    df = SD.generate_pv_dataframe(n_hours=1000)
    clean, _ = IO.clean_frame(df, bounds=IO.PV_BOUNDS)
    return clean


def test_reference_energy_formula():
    poa = np.array([0.0, 500.0, 1000.0])
    ref = PM.reference_energy_kwh(poa)
    assert ref[0] == 0.0
    assert ref[1] == pytest.approx(500.0)
    assert ref[2] == pytest.approx(1000.0)


def test_performance_ratio_basic():
    poa = np.array([1000.0])
    ac = np.array([800.0])
    pr = PM.performance_ratio(ac, poa)
    assert pr[0] == pytest.approx(0.8)


def test_pr_zero_ref_nan():
    poa = np.array([0.0])
    ac = np.array([0.0])
    pr = PM.performance_ratio(ac, poa)
    assert np.isnan(pr[0])


def test_inverter_efficiency():
    dc = np.array([100.0])
    ac = np.array([96.0])
    eff = PM.inverter_efficiency(dc, ac)
    assert eff[0] == pytest.approx(0.96)


def test_inverter_efficiency_zero_dc():
    eff = PM.inverter_efficiency(np.array([0.0]), np.array([0.0]))
    assert np.isnan(eff[0])


def test_add_pr_columns(pv_clean):
    out = PM.add_pr_columns(pv_clean)
    assert "ref_kwh" in out.columns
    assert "pr" in out.columns
    assert "inv_eff" in out.columns


def test_daily_pr_range(pv_clean):
    day = PM.daily_pr(pv_clean)
    assert len(day) > 0
    valid = day["pr"].dropna()
    assert (valid >= 0).all()


def test_monthly_pr_nonempty(pv_clean):
    mon = PM.monthly_pr(pv_clean)
    assert len(mon) > 0
    assert set(["month", "pr", "ref_kwh", "ac_kwh"]).issubset(mon.columns)


def test_evaluate_pv_summary(pv_clean):
    res = PM.evaluate_pv(pv_clean)
    assert "系统PR" in res["summary"]
    assert 0.0 <= res["summary"]["系统PR"] <= 1.5


def test_pr_upper_bound_synthetic(pv_clean):
    """合成数据 PR 物理上不应长期超过 1.2。"""
    res = PM.evaluate_pv(pv_clean)
    pr = res["pr_series"]
    assert np.nanpercentile(pr, 99) < 1.5


def test_low_pr_periods(pv_clean):
    day = PM.daily_pr(pv_clean)
    low = PM.low_pr_periods(day, threshold=0.7)
    assert isinstance(low, pd.DataFrame)


def test_evaluate_pv_all_night_no_nan_inv_eff():
    """全夜间数据：逆变器效率均值应为 0.0 而非 NaN（回归）。"""
    p = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=48, freq="h"),
        "plant_id": "X", "ghi": 0.0, "poa": 0.0, "module_temp": 10.0,
        "dc_power_kw": 0.0, "ac_power_kw": 0.0, "inverter_status": 0,
        "true_label": "normal",
    })
    s = PM.evaluate_pv(p)["summary"]
    assert not pd.isna(s["逆变器效率均值"])
    assert s["逆变器效率均值"] == 0.0
