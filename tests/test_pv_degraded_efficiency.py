"""光伏评估缺 dc_power_kw 时逆变器效率不可得测试（v0.1.30，经用户授权改 pv_model.py）。

缺陷：`evaluate_pv` 在缺 `dc_power_kw`（inv_eff 列不存在/全 NaN）时把「逆变器效率均值」报成 0.0，
看板上看起来像「效率 0%」，实际是不可得。修法：缺列 → None + `degraded` 标记；
「列存在但全夜间无有效值」保持 0.0（原回归测试 test_evaluate_pv_all_night_no_nan_inv_eff）。
"""
import numpy as np
import pandas as pd
import pytest

from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import pipeline as PL
from src import pv_model as PM
from src import synth_data as SD


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


def test_full_columns_inverter_efficiency_unchanged(pv_full):
    """完整列：逆变器效率均值仍为 0.9168，degraded 为空。"""
    ev = PM.evaluate_pv(pv_full)
    assert ev["summary"]["逆变器效率均值"] == pytest.approx(0.9168, abs=5e-4)
    assert ev.get("degraded") == []


def test_missing_dc_inverter_efficiency_is_none(pv_full):
    """缺 dc_power_kw：逆变器效率不可得 → None，不再伪装 0.0。"""
    ev = PM.evaluate_pv(pv_full.drop(columns=["dc_power_kw"]))
    assert ev["summary"]["逆变器效率均值"] is None
    assert ev["degraded"] == ["dc_power_kw"]


def test_missing_dc_does_not_break_other_summary_keys(pv_full):
    """缺 dc 时其他 summary 键（PR、总发电量等）仍正常计算，不受逆变器效率改动牵连。"""
    full = PM.evaluate_pv(pv_full)["summary"]
    nodc = PM.evaluate_pv(pv_full.drop(columns=["dc_power_kw"]))["summary"]
    for k in ("系统PR", "PR中位数", "PR均值", "PR标准差", "总发电量_kWh", "参考发电量_kWh", "白天样本数"):
        assert nodc[k] == pytest.approx(full[k], rel=1e-9), k


def test_all_night_with_dc_still_zero():
    """列存在但全夜间无有效值：保持 0.0（原有回归测试的行为，不可被 None 改动破坏）。"""
    p = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=48, freq="h"),
        "plant_id": "X", "ghi": 0.0, "poa": 0.0, "module_temp": 10.0,
        "dc_power_kw": 0.0, "ac_power_kw": 0.0, "inverter_status": 0,
        "true_label": "normal",
    })
    ev = PM.evaluate_pv(p)
    assert ev["summary"]["逆变器效率均值"] == 0.0
    assert ev["degraded"] == []


def test_dc_present_but_all_nan_keeps_zero(pv_full):
    """列存在但全 NaN：按原口径沿用 0.0（不误报为缺列）。"""
    work = pv_full.copy()
    work["dc_power_kw"] = np.nan
    ev = PM.evaluate_pv(work)
    assert ev["summary"]["逆变器效率均值"] == 0.0
    assert ev["degraded"] == []


def test_pipeline_degraded_includes_evaluate_pv_marker(pv_full):
    """pipeline 的 degraded 汇总评估层与诊断层的标记（去重）。"""
    res = PL.run_pv_pipeline(pv_full.drop(columns=["dc_power_kw"]))
    assert "dc_power_kw" in res["degraded"]
    assert res["degraded"].count("dc_power_kw") == 1
    assert "dc_power_kw" in str(res["kpis"]["诊断降级字段"])
    full = PL.run_pv_pipeline(pv_full)
    assert full["degraded"] == []
    assert full["kpis"]["诊断降级字段"] == "无"


def test_pipeline_metrics_and_loss_unchanged(pv_full):
    """缺 dc 的 pipeline 降级结果：指标/损失计算不因 None 报错，完整列不变。"""
    res = PL.run_pv_pipeline(pv_full.drop(columns=["dc_power_kw"]))
    assert res["metrics"]["binary"]["f1"] == pytest.approx(0.9429, abs=5e-4)
    assert res["loss_summary"]["总损失电量_kWh"] > 0
    full = PL.run_pv_pipeline(pv_full)
    assert full["metrics"]["binary"]["f1"] == pytest.approx(0.9630, abs=5e-4)


def test_low_pr_diagnosis_missing_dc_locked(pv_full):
    """低 PR 诊断缺 dc：inv_eff_median 为 None、cause 与完整列一致（14 天）。"""
    a = PM.low_pr_diagnosis(pv_full)
    b = PM.low_pr_diagnosis(pv_full.drop(columns=["dc_power_kw"]))
    assert len(a) == len(b) == 14
    assert (a["cause"].to_numpy() == b["cause"].to_numpy()).all()
    assert b["inv_eff_median"].isna().all()
    assert a["inv_eff_median"].notna().all()
