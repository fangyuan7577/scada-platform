"""光伏缺可选诊断列的降级行为测试（v0.1.28，经用户授权修改核心诊断文件）。

缺陷：缺 `dc_power_kw` 时 `dc_yield=0` 让产额漂移判据对正常白天样本全量误报（3312 条）；
缺 `module_temp` 时退回未温度归一化产额，误报 120 条。修复：缺列 → 判据显式跳过 + 降级可见。
"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import pipeline as PL
from src import synth_data as SD


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


@pytest.fixture(scope="module")
def pv_det(pv_full):
    return AN.detect_pv(pv_full)


def _metrics(out):
    b = M.binary_metrics(out["true_label"], out["pred_label"])
    mc = M.multiclass_metrics(out["true_label"], out["pred_label"], labels=C.LABELS)
    return b, mc


def _normal_fp(out, col="sensor_drift"):
    return int(((out["true_label"] == "normal") & (out["pred_label"] == col)).sum())


# ----------------------------------------------------------------------
# 1) 完整列：行为不回退
# ----------------------------------------------------------------------
def test_full_columns_unchanged(pv_det):
    """完整列时预测口径不变：P 0.9967 / F1 0.9630 / drift 0.480 / normal→drift 0。"""
    b, mc = _metrics(pv_det)
    assert b["precision"] == pytest.approx(0.9967, abs=5e-4)
    assert b["f1"] == pytest.approx(0.9630, abs=5e-4)
    assert mc["per_class_recall"]["sensor_drift"] == pytest.approx(0.48, abs=1e-9)
    assert _normal_fp(pv_det) == 0
    assert pv_det.attrs.get("degraded") == []


def test_full_columns_labels_equal_without_true_label(pv_full):
    a = AN.detect_pv(pv_full)
    b = AN.detect_pv(pv_full.drop(columns=["true_label"]))
    assert (a["pred_label"].to_numpy() == b["pred_label"].to_numpy()).all()


# ----------------------------------------------------------------------
# 2) 缺 dc_power_kw：产额判据跳过，不再全量误报
# ----------------------------------------------------------------------
def test_missing_dc_no_mass_false_drift(pv_full, pv_det):
    """缺 dc_power_kw 时不得再出现「产额=0」造成的 3312 条漂移误报。"""
    out = AN.detect_pv(pv_full.drop(columns=["dc_power_kw"]))
    assert _normal_fp(out) == 0
    assert int(((out["true_label"] == "normal") & (out["pred_label"] != "normal")).sum()) == 0
    # 漂移只剩 GHI 超晴空判据：19 条，全部是真漂移
    drift = out[out["pred_label"] == "sensor_drift"]
    assert len(drift) == 19
    assert (drift["true_label"] == "sensor_drift").all()


def test_missing_dc_metrics_are_sane(pv_full):
    out = AN.detect_pv(pv_full.drop(columns=["dc_power_kw"]))
    b, mc = _metrics(out)
    assert b["precision"] >= 0.999
    assert b["f1"] >= 0.94
    assert mc["per_class_recall"]["underperform"] >= 0.95
    assert mc["per_class_recall"]["sensor_drift"] >= 0.10   # 仅 GHI 判据仍能抓到一部分
    assert "dc_power_kw" in out.attrs.get("degraded", [])


def test_missing_dc_underperform_uses_pr_baseline(pv_full):
    """缺 dc 时欠性能判据改用 PR 中位基准（dc_yield 不可得），仍能识别欠性能。"""
    out = AN.detect_pv(pv_full.drop(columns=["dc_power_kw"]))
    b, mc = _metrics(out)
    assert mc["per_class_recall"]["underperform"] >= 0.95
    # 不因为缺 dc 就把「逆变器效率低」判据当作有效（inv 为 NaN → 不触发）
    assert b["precision"] >= 0.999


def test_dc_present_still_detects_yield_drift(pv_det):
    """有 dc 时产额/温度归一化判据仍生效（84 条漂移、全部为真漂移）。"""
    drift = pv_det[pv_det["pred_label"] == "sensor_drift"]
    assert len(drift) == 84
    assert (drift["true_label"] == "sensor_drift").all()


# ----------------------------------------------------------------------
# 3) 缺 module_temp：不拿未归一化产额凑阈值
# ----------------------------------------------------------------------
def test_missing_temp_skips_yield_rule(pv_full, pv_det):
    """缺 module_temp 时产额判据应显式跳过（不再有 120 条正常样本被误判漂移）。"""
    out = AN.detect_pv(pv_full.drop(columns=["module_temp"]))
    assert _normal_fp(out) == 0
    assert "module_temp" in out.attrs.get("degraded", [])
    # 只剩 GHI 超晴空判据
    assert int((out["pred_label"] == "sensor_drift").sum()) == 19


def test_missing_temp_metrics(pv_full):
    out = AN.detect_pv(pv_full.drop(columns=["module_temp"]))
    b, mc = _metrics(out)
    assert b["precision"] >= 0.996
    assert b["f1"] >= 0.95
    assert mc["per_class_recall"]["underperform"] >= 0.95


# ----------------------------------------------------------------------
# 4) 缺 ghi / inverter_status：既有降级行为不回退 + 标记可见
# ----------------------------------------------------------------------
def test_missing_ghi_flagged_and_metrics(pv_full, pv_det):
    out = AN.detect_pv(pv_full.drop(columns=["ghi"]))
    assert out.attrs.get("degraded") == ["ghi"]
    b, mc = _metrics(out)
    assert b["f1"] >= 0.96
    assert mc["per_class_recall"]["underperform"] >= 0.95
    # ghi 判据停用后，漂移召回仅略降（温度归一化产额判据仍在）
    assert mc["per_class_recall"]["sensor_drift"] >= 0.45


def test_missing_status_code_does_not_fake_status(pv_full):
    """缺 inverter_status 时不能用「状态=正常」冒充：状态码判据跳过、降级标记可见。"""
    out = AN.detect_pv(pv_full.drop(columns=["inverter_status"]))
    assert "inverter_status" in out.attrs.get("degraded", [])
    b, mc = _metrics(out)
    # 状态码依赖的限电/降容判据停用 → curtailment 召回 0，属真实降级
    assert mc["per_class_recall"]["curtailment"] == 0.0
    # 正常样本不被误判（precision 仍高）
    assert b["precision"] >= 0.98


def test_missing_all_optional_columns(pv_full):
    """只给 poa / ac_power_kw 时流程不崩，全部四个可选列都进降级标记。"""
    cols = ["timestamp", "poa", "ac_power_kw", "true_label"]
    out = AN.detect_pv(pv_full[cols].copy())
    assert set(out.attrs.get("degraded", [])) == {"dc_power_kw", "module_temp", "ghi", "inverter_status"}
    assert out["pred_label"].notna().all()


# ----------------------------------------------------------------------
# 5) 降级传播到 pipeline / 报告
# ----------------------------------------------------------------------
def test_pipeline_reports_pv_degraded(pv_full):
    res = PL.run_pv_pipeline(pv_full.drop(columns=["dc_power_kw"]))
    assert res["degraded"] == ["dc_power_kw"]
    assert "dc_power_kw" in str(res["kpis"]["诊断降级字段"])
    full = PL.run_pv_pipeline(pv_full)
    assert full["degraded"] == []
    assert full["kpis"]["诊断降级字段"] == "无"


def test_pipeline_pv_standard_metrics_unchanged(pv_full):
    res = PL.run_pv_pipeline(pv_full)
    assert res["metrics"]["binary"]["f1"] == pytest.approx(0.9630, abs=5e-4)
    assert abs(res["loss_summary"]["总损失电量_kWh"] - 161330.9) < 1.0


def test_missing_required_column_marked():
    out = AN.detect_pv(pd.DataFrame({"poa": [1.0, 2.0]}))
    assert out.attrs.get("degraded") == ["ac_power_kw"]
    assert (out["pred_label"] == "normal").all()
