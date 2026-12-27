"""缺失可选诊断列的降级行为测试（v0.1.27，经用户授权修改核心诊断文件）。

背景：`anomaly._col` 缺列时返回全 0，`rotor_rpm` 缺失被当成「转速=0」→ 掩蔽漂移/停机判据对
近切入正常样本全量触发（静默过度诊断）。修复原则：**缺列 = 判据显式跳过 + 降级可见**，不得当 0。
"""
import json

import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import pipeline as PL
from src import report as RP
from src import synth_data as SD


@pytest.fixture(scope="module")
def wind_full():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    return df


@pytest.fixture(scope="module")
def wind_full_det(wind_full):
    return AN.detect_wind(wind_full)


# ----------------------------------------------------------------------
# 1) 有 rotor_rpm：行为必须与修复前逐行一致（不使用 true_label）
# ----------------------------------------------------------------------
def test_with_rpm_labels_unchanged(wind_full, wind_full_det):
    """有 rotor_rpm 时预测不变：风电 F1 0.9823、drift 召回 0.80、normal→drift 11。"""
    b = M.binary_metrics(wind_full_det["true_label"], wind_full_det["pred_label"])
    mc = M.multiclass_metrics(wind_full_det["true_label"], wind_full_det["pred_label"], labels=C.LABELS)
    assert b["f1"] == pytest.approx(0.9823, abs=5e-4)
    assert b["precision"] == pytest.approx(0.9915, abs=5e-4)
    assert mc["per_class_recall"]["sensor_drift"] == pytest.approx(0.80, abs=1e-9)
    n_fp = int(((wind_full_det["true_label"] == "normal") & (wind_full_det["pred_label"] == "sensor_drift")).sum())
    assert n_fp == 11
    assert wind_full_det.attrs.get("degraded") == []


def test_true_label_still_not_used_when_columns_missing(wind_full):
    """删除 true_label 后（并同时缺 rotor_rpm）预测仍完全一致，证明未泄漏。"""
    a = AN.detect_wind(wind_full.drop(columns=["rotor_rpm"]))
    b = AN.detect_wind(wind_full.drop(columns=["rotor_rpm", "true_label"]))
    assert (a["pred_label"].to_numpy() == b["pred_label"].to_numpy()).all()


# ----------------------------------------------------------------------
# 2) 缺 rotor_rpm：判据显式跳过，不再把缺失当 0
# ----------------------------------------------------------------------
def test_missing_rpm_masked_rule_skipped(wind_full):
    """缺 rotor_rpm 时，近切入正常样本（功率≈0、风速≥切入）不得再被判 sensor_drift。"""
    full = AN.detect_wind(wind_full)
    no_rpm = AN.detect_wind(wind_full.drop(columns=["rotor_rpm"]))
    # 修复前这些正常样本被误判为 drift（2000h 样本 77 条）；修复后 normal→drift 应为 0
    assert int(((wind_full["true_label"] == "normal") & (no_rpm["pred_label"] == "sensor_drift")).sum()) == 0
    # 被修复的样本：有转速读数>0.5 且原判 normal，现在也不再误判为 shutdown
    assert int((no_rpm["pred_label"] == "shutdown").sum()) == int((full["pred_label"] == "shutdown").sum())


def test_missing_rpm_prevents_shutdown_false_positive(wind_full):
    """缺 rotor_rpm 时不得因「转速=0」把限电/欠性能/正常误判为停机。"""
    full = AN.detect_wind(wind_full)
    no_rpm = AN.detect_wind(wind_full.drop(columns=["rotor_rpm"]))
    for lab in ("normal", "curtailment", "underperform"):
        sel_full = full["pred_label"] == lab
        sel_no = no_rpm["pred_label"] == lab
        # 缺转速时只剩 status==2 会判停机，其余类别的停机数不得增加
        assert int((no_rpm.loc[sel_full, "pred_label"] == "shutdown").sum()) == 0, lab
    assert int((no_rpm["pred_label"] == "shutdown").sum()) == int((full["true_label"] == "shutdown").sum())


def test_missing_rpm_metrics_do_not_collapse(wind_full):
    """缺 rotor_rpm 的全年指标：precision 不降、F1 不低于 0.97（降级后仍有可用结论）。"""
    no_rpm = AN.detect_wind(wind_full.drop(columns=["rotor_rpm"]))
    b = M.binary_metrics(no_rpm["true_label"], no_rpm["pred_label"])
    mc = M.multiclass_metrics(no_rpm["true_label"], no_rpm["pred_label"], labels=C.LABELS)
    assert b["precision"] >= 0.999
    assert b["f1"] >= 0.97
    assert mc["per_class_recall"]["sensor_drift"] >= 0.55     # 能观测的斜坡漂移仍可检出
    assert mc["per_class_recall"]["curtailment"] >= 0.99
    assert mc["per_class_recall"]["shutdown"] >= 0.99


def test_masked_drift_still_detected_when_rpm_present():
    """有 rotor_rpm 的掩蔽式漂移仍被检出（不是把整条判据删掉）。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=40, freq="h"),
        "wind_speed": np.full(40, 4.2), "power_kw": np.zeros(40),
        "rotor_rpm": np.zeros(40), "status": np.full(40, C.STATUS_NORMAL),
    })
    out = AN.detect_wind(df)
    assert (out["pred_label"] == "sensor_drift").mean() > 0.9


def test_ws_resid_rule_skipped_without_rpm(wind_full):
    """缺 rotor_rpm 时 ws_resid 恒为 0，不得触发风速-转速一致性漂移判据。"""
    no_rpm = AN.detect_wind(wind_full.drop(columns=["rotor_rpm"]))
    # 修复后 drift 只剩「残差显著为负」这一条；不再有 m_ws_resid 造成的额外漂移
    # 用正常样本验证：正常样本被判 drift 的条数为 0
    assert int(((no_rpm["true_label"] == "normal") & (no_rpm["pred_label"] == "sensor_drift")).sum()) == 0


# ----------------------------------------------------------------------
# 3) 缺 status：不得把「缺失」当「状态正常」
# ----------------------------------------------------------------------
def test_missing_status_masked_drift_skipped(wind_full):
    """缺 status 时掩蔽漂移判据显式跳过：正常样本不再被误判为漂移，只留残差类判据。

    注意：缺 status 本身会让 curtailment/underperform（依赖状态码）无法识别，F1 必然下降，
    这里只断言「不因缺失值伪造状态」的行为边界，不要求指标恢复到完整列水平。
    """
    no_status = AN.detect_wind(wind_full.drop(columns=["status"]))
    assert "status" in no_status.attrs.get("degraded", [])
    assert int(((wind_full["true_label"] == "normal") & (no_status["pred_label"] == "sensor_drift")).sum()) == 0
    b = M.binary_metrics(no_status["true_label"], no_status["pred_label"])
    mc = M.multiclass_metrics(no_status["true_label"], no_status["pred_label"], labels=C.LABELS)
    assert b["precision"] >= 0.98
    assert mc["per_class_recall"]["shutdown"] >= 0.85   # 停机仍可由功率≈0+风速识别（不依赖转速）
    assert mc["per_class_recall"]["curtailment"] == 0.0  # 依赖状态码的判据确实已停用（降级可见）


def test_degraded_marker_lists_missing_columns(wind_full):
    """attrs['degraded'] 必须准确列出缺失的诊断列（缺 rotor_rpm / status）。"""
    assert AN.detect_wind(wind_full.drop(columns=["rotor_rpm"])).attrs["degraded"] == ["rotor_rpm"]
    assert AN.detect_wind(wind_full.drop(columns=["status"])).attrs["degraded"] == ["status"]
    both = AN.detect_wind(wind_full.drop(columns=["rotor_rpm", "status"]))
    assert set(both.attrs["degraded"]) == {"rotor_rpm", "status"}
    assert AN.detect_wind(wind_full).attrs["degraded"] == []


def test_pipeline_exposes_degraded_and_kpi(wind_full):
    """主流程（经授权改动的 pipeline.py）把降级列表写进结果字典与 KPI。"""
    res = PL.run_wind_pipeline(wind_full.drop(columns=["rotor_rpm"]))
    assert res["degraded"] == ["rotor_rpm"]
    assert "rotor_rpm" in str(res["kpis"]["诊断降级字段"])
    full = PL.run_wind_pipeline(wind_full)
    assert full["degraded"] == []
    assert full["kpis"]["诊断降级字段"] == "无"


def test_cli_analyze_reports_degraded(tmp_path, capsys):
    """CLI analyze 的 JSON 输出含 degraded 字段（可见降级）。"""
    from src import cli

    df = SD.generate_wind_dataframe(n_hours=300).drop(columns=["rotor_rpm"])
    csv = tmp_path / "no_rpm.csv"
    df.to_csv(csv, index=False, encoding="utf-8")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", str(csv)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["degraded"] == ["rotor_rpm"]


def test_report_degraded_banner(tmp_path):
    """HTML 简报在有降级时给出可见提示；无降级时不出现该提示。"""
    p = RP.export_html_report(tmp_path / "d.html", inputs=RP.ReportInputs(kind="wind", degraded=["rotor_rpm"]))
    text = p.read_text(encoding="utf-8")
    assert "诊断降级" in text and "rotor_rpm" in text
    q = RP.export_html_report(tmp_path / "ok.html", inputs=RP.ReportInputs(kind="wind", degraded=[]))
    assert "诊断降级" not in q.read_text(encoding="utf-8")


def test_empty_and_required_missing_inputs_are_marked():
    """空表/缺必需列时 attrs['degraded'] 给出实际缺失的必需列（不误报无关列）。"""
    e = AN.detect_wind(pd.DataFrame())
    assert e.attrs.get("degraded") == []
    r = AN.detect_wind(pd.DataFrame({"power_kw": [0.0]}))
    assert r.attrs.get("degraded") == ["wind_speed"]
