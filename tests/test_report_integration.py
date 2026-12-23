"""报告导出集成测试（v0.1.14）：低 PR 诊断与风机质量小节。"""
import pandas as pd
import pytest

from src import report as RP
from src import loss_econ as LE
from src import synth_data as SD
from src import io_utils as IO
from src import anomaly as AN
from src import pv_model as PM


@pytest.fixture(scope="module")
def pv_loss_and_lowpr():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(n_hours=3000), bounds=IO.PV_BOUNDS)
    det = AN.detect_pv(df)
    loss = LE.compute_pv_loss(det)
    low = PM.low_pr_diagnosis(df)
    return loss, low


@pytest.fixture(scope="module")
def wind_loss():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=3000), bounds=IO.WIND_BOUNDS)
    det = AN.detect_wind(df)
    return LE.compute_wind_loss(det)


def test_export_all_writes_low_pr_csv(tmp_path, pv_loss_and_lowpr):
    loss, low = pv_loss_and_lowpr
    metrics = {"binary": {"f1": 0.96}, "multiclass": {"macro_f1": 0.9, "per_class_recall": {}}}
    ls = LE.loss_summary(loss, "pv")
    paths = RP.export_all(loss, metrics, ls, tmp_path, kind="pv", low_pr=low)
    assert "low_pr" in paths
    assert paths["low_pr"].exists()


def test_export_all_without_low_pr_no_crash(tmp_path, wind_loss):
    metrics = {"binary": {}, "multiclass": {}}
    ls = LE.loss_summary(wind_loss, "wind")
    paths = RP.export_all(wind_loss, metrics, ls, tmp_path, kind="wind", quality={"Weibull_k": 1.9})
    assert paths["html"].exists()
    assert "low_pr" not in paths


def test_html_contains_quality_section(tmp_path, wind_loss):
    ls = LE.loss_summary(wind_loss, "wind")
    p = RP.export_html_report(tmp_path / "q.html", kpis={}, metrics={}, loss_summary=ls,
                              quality={"Weibull_k": 1.9, "Weibull_c": 8.5})
    text = p.read_text(encoding="utf-8")
    assert "风机质量与风资源" in text
    assert "Weibull_k" in text


def test_html_contains_low_pr_section(tmp_path, pv_loss_and_lowpr):
    loss, low = pv_loss_and_lowpr
    ls = LE.loss_summary(loss, "pv")
    p = RP.export_html_report(tmp_path / "l.html", kpis={}, metrics={}, loss_summary=ls,
                              low_pr=low if not low.empty else pd.DataFrame({"date": [], "cause": []}))
    assert "低 PR 日诊断" in p.read_text(encoding="utf-8")


def test_html_no_data_sections_safe(tmp_path, wind_loss):
    """不传 low_pr / quality 时，报告应正常生成（占位、不崩）。"""
    ls = LE.loss_summary(wind_loss, "wind")
    p = RP.export_html_report(tmp_path / "n.html", kpis={}, metrics={}, loss_summary=ls)
    t = p.read_text(encoding="utf-8")
    assert "（无风机质量数据）" in t
    assert "\ufffd" not in t
