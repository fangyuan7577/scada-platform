"""报告参数 dataclass 重构测试（v0.1.20）。"""
import pandas as pd
import pytest

from src import report as RP
from src import loss_econ as LE
from src import synth_data as SD
from src import io_utils as IO
from src import anomaly as AN


@pytest.fixture(scope="module")
def wind_loss():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return LE.compute_wind_loss(AN.detect_wind(df))


def test_report_inputs_dataclass_defaults():
    ri = RP.ReportInputs()
    assert ri.kind == "wind"
    assert ri.kpis == {} and ri.metrics == {}
    assert ri.low_pr is None and ri.recoverable is None


def test_export_html_with_dataclass(tmp_path, wind_loss):
    ls = LE.loss_summary(wind_loss, "wind")
    ri = RP.ReportInputs(kpis={"记录数": 100}, metrics={"binary": {}, "multiclass": {}},
                         loss_summary=ls, kind="wind")
    p = RP.export_html_report(tmp_path / "d.html", inputs=ri)
    assert p.exists()
    assert "关键指标" in p.read_text(encoding="utf-8")


def test_export_all_with_dataclass(tmp_path, wind_loss):
    ls = LE.loss_summary(wind_loss, "wind")
    ri = RP.ReportInputs(metrics={"binary": {"f1": 0.9}, "multiclass": {"macro_f1": 0.9}},
                         loss_summary=ls, kpis={}, kind="wind")
    paths = RP.export_all(wind_loss, out_dir=tmp_path, inputs=ri)
    assert paths["summary"].exists()
    assert paths["html"].exists()


def test_export_all_legacy_kwargs_still_work(tmp_path, wind_loss):
    """旧式关键字调用必须仍可用（兼容性红线）。"""
    ls = LE.loss_summary(wind_loss, "wind")
    paths = RP.export_all(wind_loss, {"binary": {"f1": 0.9}, "multiclass": {}}, ls,
                          tmp_path, kind="wind", kpis={"a": 1})
    assert paths["html"].exists()


def test_dataclass_missing_fields_safe(tmp_path):
    """缺省字段（空 metrics/loss_summary）时也能导出、不崩。"""
    ri = RP.ReportInputs()
    p = RP.export_html_report(tmp_path / "e.html", inputs=ri)
    assert p.exists()
