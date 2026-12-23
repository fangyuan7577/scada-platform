"""数据质量报告测试（v0.1.15）。"""
import pandas as pd
import pytest

from src import report as RP
from src import synth_data as SD
from src import io_utils as IO


@pytest.fixture(scope="module")
def wind_q():
    df, q = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return df, q


def test_quality_csv_frame_columns(wind_q):
    _, q = wind_q
    frame = RP.quality_csv_frame(q)
    assert list(frame.columns) == RP.QUALITY_COLUMNS
    labels = set(frame["指标"])
    assert "记录数" in labels and "重复行" in labels and "越限置NaN数" in labels


def test_export_quality_csv(wind_q, tmp_path):
    df, q = wind_q
    p = RP.export_quality(df, q, tmp_path / "q.csv")
    assert p.exists()
    frame = pd.read_csv(p)
    assert "指标" in frame.columns and "值" in frame.columns
    assert (frame["指标"] == "数据行数(df)").any()


def test_quality_html_contains_metrics(wind_q):
    _, q = wind_q
    h = RP.quality_html(q)
    assert "缺失率" in h
    assert "<table" in h


def test_quality_empty_safe():
    assert RP.quality_csv_frame(None).empty
    assert "无数据质量信息" in RP.quality_html(None)


def test_quality_no_status_field():
    """无状态字段的质量摘要：状态计数行应显示"无状态字段"，不报错。"""
    from src.io_utils import QualitySummary
    q = QualitySummary(n_records=10, missing_rate={"x": 0.1}, status_counts={})
    frame = RP.quality_csv_frame(q)
    assert (frame["指标"] == "状态计数").any()
    assert "无状态字段" in set(frame["值"].astype(str))


def test_quality_html_in_report(tmp_path, wind_q):
    df, q = wind_q
    p = RP.export_html_report(tmp_path / "r.html", kpis={}, metrics={}, loss_summary={}, data_quality=q)
    text = p.read_text(encoding="utf-8")
    assert "数据质量" in text
    assert "\ufffd" not in text
