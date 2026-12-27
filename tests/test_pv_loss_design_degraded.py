"""光伏缺 inverter_status 时损失 design_pr 不再把缺失当「全部正常」（v0.1.35，经用户授权）。

缺陷（实测，seed=42 全年）：`loss_econ.compute_pv_loss` 的 `status = ... if col in columns else zeros`
→ 缺 `inverter_status` 时 `normal_day` = 全部白天样本（含限电/欠性能/停机），`design_pr` 中位从正常白天 0.9128
变成全白天 0.9057 → 总损失 161,330.9 → 152,391.2（−5.5%），且 `degraded` 无标记。
修法：缺状态码时用「预测为 normal 的白天样本」的 PR 中位作降级基准（pred_label 来自检测，不读 true_label），
返回的 loss DataFrame `attrs["degraded"]=["inverter_status"]`，pipeline 并入统一 degraded/KPI。
"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import loss_econ as LE
from src import pipeline as PL
from src import synth_data as SD


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


@pytest.fixture(scope="module")
def pv_nostatus(pv_full):
    return pv_full.drop(columns=["inverter_status"])


def test_full_status_loss_unchanged(pv_full):
    r = PL.run_pv_pipeline(pv_full)
    assert r["loss_summary"]["总损失电量_kWh"] == pytest.approx(161330.9, abs=1.0)
    assert r["degraded"] == []
    assert r["kpis"]["诊断降级字段"] == "无"


def test_nostatus_design_pr_uses_predicted_normal(pv_full, pv_nostatus):
    """缺状态码时 design_pr 应为预测 normal 的白天 PR 中位（0.9155），不是全白天 0.9057。"""
    det = AN.detect_pv(pv_nostatus)
    out = LE.compute_pv_loss(det)
    ref = pv_nostatus["poa"].to_numpy(float) / 1000.0 * C.PV_CAPACITY_KWP
    implied = float(out["theoretical_kwh"].sum() / ref.sum())
    assert implied == pytest.approx(0.9155, abs=5e-4)
    assert implied != pytest.approx(0.9057, abs=5e-4)


def test_nostatus_loss_moves_toward_full_baseline(pv_full, pv_nostatus):
    """修后总损失 164,746（此前 152,391；完整列 161,331）——不再系统性低估 5.5%。"""
    base = PL.run_pv_pipeline(pv_full)["loss_summary"]["总损失电量_kWh"]
    got = PL.run_pv_pipeline(pv_nostatus)["loss_summary"]["总损失电量_kWh"]
    assert got == pytest.approx(164746.3, abs=2.0)
    assert abs(got - base) / base < 0.025      # 修前 5.5%


def test_nostatus_degraded_marker_on_loss_df(pv_nostatus):
    det = AN.detect_pv(pv_nostatus)
    out = LE.compute_pv_loss(det)
    assert out.attrs.get("degraded") == ["inverter_status"]
    full_det = AN.detect_pv(pv_nostatus.assign(inverter_status=0))
    assert LE.compute_pv_loss(full_det).attrs.get("degraded") == []


def test_pipeline_merges_loss_degraded(pv_nostatus):
    r = PL.run_pv_pipeline(pv_nostatus)
    assert "inverter_status" in r["degraded"]
    assert r["degraded"].count("inverter_status") == 1
    assert "inverter_status" in r["kpis"]["诊断降级字段"]


def test_nostatus_does_not_use_true_label(pv_nostatus):
    """降级基准用的是 pred_label，不是 true_label：去掉 true_label 后 design PR / 损失不变。"""
    a = PL.run_pv_pipeline(pv_nostatus)
    b = PL.run_pv_pipeline(pv_nostatus.drop(columns=["true_label"]))
    assert a["loss_summary"]["总损失电量_kWh"] == pytest.approx(b["loss_summary"]["总损失电量_kWh"], abs=0.01)
    implied_a = a["loss_df"]["theoretical_kwh"].sum() / (pv_nostatus["poa"].sum() / 1000 * 1000)
    implied_b = b["loss_df"]["theoretical_kwh"].sum() / (pv_nostatus["poa"].sum() / 1000 * 1000)
    assert implied_a == pytest.approx(implied_b, abs=1e-9)


def test_nostatus_fallback_when_no_pred_label(pv_nostatus):
    """连 pred_label 都没有时退回全部白天样本（旧行为），仍然安全不崩。"""
    out = LE.compute_pv_loss(pv_nostatus)
    assert len(out) == len(pv_nostatus)
    assert np.isfinite(out["loss_kwh"]).all()
    assert "inverter_status" in out.attrs.get("degraded", [])


def test_nostatus_fallback_when_too_few_normal_points(pv_nostatus):
    """预测 normal 的白天样本 ≤5 时退回默认 design_pr=0.8（不低于 0.5 下限）。"""
    df = pv_nostatus.copy()
    df["pred_label"] = "underperform"
    out = LE.compute_pv_loss(df)
    ref = df["poa"].to_numpy(float) / 1000.0 * C.PV_CAPACITY_KWP
    implied = float(out["theoretical_kwh"].sum() / ref.sum())
    assert implied == pytest.approx(0.8, abs=1e-6)


def test_nostatus_metrics_unchanged(pv_full, pv_nostatus):
    """本修复只动损失 design_pr，检测指标不受影响。"""
    a = PL.run_pv_pipeline(pv_full)
    b = PL.run_pv_pipeline(pv_nostatus)
    assert a["metrics"]["binary"]["f1"] == pytest.approx(0.9630, abs=5e-4)
    assert b["metrics"]["binary"]["f1"] == pytest.approx(0.5199, abs=5e-4)


def test_wind_no_status_still_reports_status_degraded():
    w = SD.generate_wind_dataframe(n_hours=500)
    r = PL.run_wind_pipeline(w.drop(columns=["status"]))
    assert "status" in r["degraded"]
