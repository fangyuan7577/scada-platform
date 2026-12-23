"""光伏低 PR 诊断增强测试。"""
import numpy as np
import pandas as pd
import pytest

from src import pv_model as PM
from src import synth_data as SD
from src import io_utils as IO


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


def test_low_pr_diagnosis_columns(pv_full):
    d = PM.low_pr_diagnosis(pv_full, threshold=0.7)
    assert list(d.columns) == PM.LOW_PR_COLUMNS
    assert isinstance(d, pd.DataFrame)


def test_low_pr_diagnosis_only_low(pv_full):
    d = PM.low_pr_diagnosis(pv_full, threshold=0.7)
    if not d.empty:
        assert (d["pr"] < 0.7).all()


def test_low_pr_diagnosis_cause_values(pv_full):
    d = PM.low_pr_diagnosis(pv_full, threshold=0.7)
    allowed = {"逆变器效率低", "低辐照天气", "疑似欠性能"}
    assert set(d["cause"].unique()).issubset(allowed)


def test_low_pr_diagnosis_low_poa_classified():
    """构造一天：辐照很低、逆变器效率正常 → 应为「低辐照天气」。

    poa=150 → 每小时 ref=150 kWh；dc=110/ac=104 → PR≈0.69(<0.7)，inv_eff≈0.95(正常)。
    """
    ts = pd.date_range("2023-03-01 06:00", periods=10, freq="h")
    df = pd.DataFrame({
        "timestamp": ts, "poa": np.full(10, 150.0), "module_temp": 15.0,
        "dc_power_kw": np.full(10, 110.0), "ac_power_kw": np.full(10, 104.0),
        "inverter_status": 0,
    })
    d = PM.low_pr_diagnosis(df, threshold=0.7, low_poa=300.0, low_inv_eff=0.85)
    assert len(d) == 1
    assert d.iloc[0]["cause"] == "低辐照天气"


def test_low_pr_diagnosis_inverter_classified():
    """构造一天：辐照正常、逆变效率极低 → 应为「逆变器效率低」。"""
    ts = pd.date_range("2023-03-01 06:00", periods=10, freq="h")
    df = pd.DataFrame({
        "timestamp": ts, "poa": np.full(10, 800.0), "module_temp": 25.0,
        "dc_power_kw": np.full(10, 700.0), "ac_power_kw": np.full(10, 400.0),
        "inverter_status": 0,
    })
    d = PM.low_pr_diagnosis(df, threshold=0.7)
    assert len(d) == 1
    assert d.iloc[0]["cause"] == "逆变器效率低"


def test_low_pr_diagnosis_empty():
    d = PM.low_pr_diagnosis(pd.DataFrame())
    assert d.empty
    assert list(d.columns) == PM.LOW_PR_COLUMNS


def test_pv_pipeline_has_low_pr_diag(pv_full):
    from src import pipeline as PL
    res = PL.run_pv_pipeline(pv_full)
    assert "low_pr_diag" in res
    assert isinstance(res["low_pr_diag"], pd.DataFrame)
    # 指标不回归
    assert res["metrics"]["binary"]["f1"] >= 0.93
