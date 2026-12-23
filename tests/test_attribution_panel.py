"""误报/漏报诊断面板测试（v0.1.22）。"""
import pandas as pd
import pytest

from src import anomaly as AN
from src import report as RP
from src import loss_econ as LE
from src import synth_data as SD
from src import io_utils as IO
from src import pipeline as PL


@pytest.fixture(scope="module")
def wind_res():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return PL.run_wind_pipeline(df)


def test_pipeline_has_attribution(wind_res):
    assert "attribution" in wind_res
    a = wind_res["attribution"]
    assert "per_class" in a and "tp" in a


def test_attribution_frame_columns(wind_res):
    f = AN.attribution_frame(wind_res["attribution"])
    assert list(f.columns) == ["类别", "TP", "FP", "FN", "召回率", "精确率"]
    assert len(f) >= 5


def test_attribution_frame_empty():
    f = AN.attribution_frame({})
    assert f.empty
    assert list(f.columns) == ["类别", "TP", "FP", "FN", "召回率", "精确率"]


def test_html_contains_attribution_table(tmp_path, wind_res):
    ls = LE.loss_summary(wind_res["loss_df"], "wind")
    af = AN.attribution_frame(wind_res["attribution"])
    ri = RP.ReportInputs(kpis={}, metrics=wind_res["metrics"], loss_summary=ls,
                         attribution_frame=af, kind="wind")
    p = RP.export_html_report(tmp_path / "a.html", inputs=ri)
    text = p.read_text(encoding="utf-8")
    assert "误报/漏报诊断" in text
    assert "\ufffd" not in text


def test_html_attribution_placeholder_without_truth(tmp_path):
    """无 attribution_frame（上传真实数据无 true_label）时给占位，不崩。"""
    ri = RP.ReportInputs(kpis={}, metrics={}, loss_summary={})
    p = RP.export_html_report(tmp_path / "b.html", inputs=ri)
    assert "跳过误报/漏报诊断" in p.read_text(encoding="utf-8")
