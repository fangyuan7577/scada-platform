"""无 true_label 时离线评估指标必须显示「不可得」而不是 0.0（v0.1.31）。

缺陷：上传真实 SCADA 数据通常没有 true_label，`evaluate_detection` 返回空 metrics，
pipeline 却用 `.get("f1", 0.0)` 把它写成 KPI `二分类F1=0.0` / `多分类MacroF1=0.0`；
HTML 简报输出「二分类 F1：0.0000」；看板 KPI 显示 0.000；CLI analyze 输出 f1=0.0。
这些看起来像「模型很差」，实为「未计算（无真值）」。修法：统一为 None / null / 不可得 + eval_available 标志；
有 true_label 时数值不变。
"""
import json

import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import cli
from src import config as C
from src import io_utils as IO
from src import pipeline as PL
from src import report as RP
from src import synth_data as SD


@pytest.fixture(scope="module")
def wind_labeled():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return df


@pytest.fixture(scope="module")
def wind_nolabel(wind_labeled):
    return wind_labeled.drop(columns=["true_label"])


@pytest.fixture(scope="module")
def pv_nolabel():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(n_hours=1500), bounds=IO.PV_BOUNDS)
    return df.drop(columns=["true_label"])


def test_no_label_kpis_are_none_not_zero(wind_nolabel):
    res = PL.run_wind_pipeline(wind_nolabel)
    assert res["eval_available"] is False
    assert res["kpis"]["二分类F1"] is None
    assert res["kpis"]["多分类MacroF1"] is None
    assert "不可得" in res["kpis"]["离线评估"]
    assert res["metrics"]["binary"] == {}


def test_no_label_detection_and_loss_still_work(wind_nolabel):
    """无真值只影响离线评估：预测、损失仍照常计算（不是整条流程停摆）。"""
    res = PL.run_wind_pipeline(wind_nolabel)
    df = res["df"]
    assert "pred_label" in df.columns and len(df) == 2000
    assert res["kpis"]["异常记录数"] > 0
    assert res["loss_summary"]["总损失电量_kWh"] > 0
    assert res["attribution"] == {}
    assert set(df["pred_label"].unique()).issubset(set(C.LABELS))


def test_labeled_pipeline_metrics_unchanged(wind_labeled):
    res = PL.run_wind_pipeline(wind_labeled)
    assert res["eval_available"] is True
    assert res["kpis"]["离线评估"] == "可用"
    assert res["kpis"]["二分类F1"] == pytest.approx(res["metrics"]["binary"]["f1"], abs=1e-4)
    assert res["kpis"]["二分类F1"] > 0.7
    assert res["kpis"]["多分类MacroF1"] > 0.7


def test_pv_no_label_kpis_none(pv_nolabel):
    res = PL.run_pv_pipeline(pv_nolabel)
    assert res["eval_available"] is False
    assert res["kpis"]["二分类F1"] is None and res["kpis"]["多分类MacroF1"] is None
    assert res["loss_summary"]["总损失电量_kWh"] > 0


def test_html_report_shows_unavailable_not_zero(tmp_path, wind_nolabel):
    res = PL.run_wind_pipeline(wind_nolabel)
    p = RP.export_html_report(tmp_path / "nolabel.html", inputs=RP.ReportInputs(
        kpis=res["kpis"], metrics=res["metrics"], loss_summary=res["loss_summary"], kind="wind"))
    text = p.read_text(encoding="utf-8")
    assert "二分类 F1：不可得" in text
    assert "多分类 Macro-F1：不可得" in text
    assert "二分类 F1：0.0000" not in text
    assert "缺少 true_label" in text
    # KPI 中 None 显示为「不可得」而不是 "None"
    assert ">None<" not in text


def test_html_report_labeled_still_shows_numbers(tmp_path, wind_labeled):
    res = PL.run_wind_pipeline(wind_labeled)
    p = RP.export_html_report(tmp_path / "labeled.html", inputs=RP.ReportInputs(
        kpis=res["kpis"], metrics=res["metrics"], loss_summary=res["loss_summary"], kind="wind"))
    text = p.read_text(encoding="utf-8")
    f1 = res["metrics"]["binary"]["f1"]
    assert f"二分类 F1：{f1:.4f}" in text
    assert "不可得" not in text.split("二、异常检测评估")[1].split("按类误报")[0]


def test_html_report_empty_metrics_placeholder(tmp_path):
    """旧式调用只给空 metrics（未传 kpis）：评估小节显示不可得，不崩。"""
    p = RP.export_html_report(tmp_path / "empty.html", kpis={}, metrics={}, loss_summary={})
    text = p.read_text(encoding="utf-8")
    assert "不可得" in text
    assert "二分类 F1：0.0000" not in text


def test_cli_analyze_no_label_emits_null(tmp_path, capsys):
    """CLI analyze 无 true_label：指标字段为 null，eval_available=false；预测/损失仍输出。"""
    df = SD.generate_wind_dataframe(n_hours=300).drop(columns=["true_label"])
    csv = tmp_path / "nolabel.csv"
    df.to_csv(csv, index=False, encoding="utf-8")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", str(csv)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["eval_available"] is False
    assert out["f1"] is None and out["precision"] is None and out["recall"] is None and out["macro_f1"] is None
    assert out["records"] == 300 and out["loss_kwh"] > 0


def test_cli_analyze_labeled_still_numbers(tmp_path, capsys):
    df = SD.generate_wind_dataframe(n_hours=300)
    csv = tmp_path / "labeled.csv"
    df.to_csv(csv, index=False, encoding="utf-8")
    assert cli.main(["analyze", "--kind", "wind", "--csv", str(csv)]) == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["eval_available"] is True
    assert isinstance(out["f1"], float) and out["f1"] > 0.7


def test_metrics_functions_unchanged_on_empty_inputs():
    """底层 metrics 的空输入口径不变（f1=0.0）——只在展示/汇总层区分「未计算」与「零分」。"""
    from src import metrics as M
    assert M.binary_metrics([], [])["f1"] == 0.0
    assert M.multiclass_metrics([], [])["macro_f1"] == 0.0
    assert M.evaluate_detection(pd.DataFrame({"pred_label": ["normal"]}))["binary"] == {}
