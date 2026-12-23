"""损失经济与报告导出测试。"""
import numpy as np
import pandas as pd
import pytest

from src import loss_econ as LE
from src import report as RP
from src import synth_data as SD
from src import io_utils as IO
from src import anomaly as AN
from src import config as C


@pytest.fixture(scope="module")
def wind_loss():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=1500), bounds=IO.WIND_BOUNDS)
    det = AN.detect_wind(df)
    return LE.compute_wind_loss(det, price=0.3949)


@pytest.fixture(scope="module")
def pv_loss():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(n_hours=1500), bounds=IO.PV_BOUNDS)
    det = AN.detect_pv(df)
    return LE.compute_pv_loss(det, price=0.3949)


def test_loss_nonnegative(wind_loss):
    assert (wind_loss["loss_kwh"] >= 0).all()


def test_loss_yuan_consistency(wind_loss):
    calc = wind_loss["loss_kwh"] * 0.3949
    assert np.allclose(wind_loss["loss_yuan"], calc.round(2), atol=0.02)


def test_loss_columns(wind_loss):
    for c in ["theoretical_kwh", "loss_kwh", "loss_yuan", "loss_category"]:
        assert c in wind_loss.columns


def test_price_scaling():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=300), bounds=IO.WIND_BOUNDS)
    det = AN.detect_wind(df)
    a = LE.compute_wind_loss(det, price=0.4)
    b = LE.compute_wind_loss(det, price=0.8)
    assert b["loss_yuan"].sum() == pytest.approx(2 * a["loss_yuan"].sum(), rel=0.01)


def test_aggregate_by_category(wind_loss):
    agg = LE.aggregate_by_category(wind_loss)
    assert "loss_category" in agg.columns
    assert "loss_kwh" in agg.columns
    assert agg["loss_kwh"].sum() >= 0


def test_aggregate_by_day(wind_loss):
    day = LE.aggregate_by_period(wind_loss, "D")
    assert "period" in day.columns
    assert len(day) > 0


def test_aggregate_by_month(wind_loss):
    mon = LE.aggregate_by_period(wind_loss, "M")
    assert len(mon) > 0


def test_loss_summary_keys(wind_loss):
    s = LE.loss_summary(wind_loss, "wind")
    assert "总损失电量_kWh" in s
    assert "总损失金额_元" in s
    assert 0.0 <= s["损失率"] <= 1.0


def test_pv_loss_nonneg(pv_loss):
    assert (pv_loss["loss_kwh"] >= 0).all()


def test_compute_loss_dispatch(wind_loss):
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=200), bounds=IO.WIND_BOUNDS)
    det = AN.detect_wind(df)
    out = LE.compute_loss(det, "wind", price=0.3)
    assert "loss_kwh" in out.columns
    with pytest.raises(ValueError):
        LE.compute_loss(det, "bad")


# ---------------- 报告 ----------------
def test_export_summary_csv(tmp_path):
    p = RP.export_summary_csv({"a": 1, "b": 2.5}, tmp_path / "s.csv")
    assert p.exists()
    df = pd.read_csv(p)
    assert "指标" in df.columns


def test_export_anomaly_csv(tmp_path, wind_loss):
    p = RP.export_anomaly_csv(wind_loss, tmp_path / "anom.csv")
    assert p.exists()
    df = pd.read_csv(p)
    if len(df):
        assert (df["pred_label"] != "normal").all()


def test_export_html_report(tmp_path, wind_loss):
    metrics = {"binary": {"f1": 0.9}, "multiclass": {"macro_f1": 0.8, "per_class_recall": {"normal": 0.99}}}
    ls = LE.loss_summary(wind_loss, "wind")
    p = RP.export_html_report(tmp_path / "r.html", kpis={"记录数": 100},
                              metrics=metrics, loss_summary=ls)
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "合成数据演示" in text
    assert "不构成运行考核依据" in text


def test_export_all(tmp_path, wind_loss):
    metrics = {"binary": {"f1": 0.9}, "multiclass": {"macro_f1": 0.8, "per_class_recall": {}}}
    ls = LE.loss_summary(wind_loss, "wind")
    paths = RP.export_all(wind_loss, metrics, ls, tmp_path, kind="wind")
    assert paths["summary"].exists()
    assert paths["anomaly"].exists()
    assert paths["html"].exists()


def test_html_no_mojibake(tmp_path, wind_loss):
    metrics = {"binary": {}, "multiclass": {}}
    ls = LE.loss_summary(wind_loss, "wind")
    p = RP.export_html_report(tmp_path / "r2.html", kpis={}, metrics=metrics, loss_summary=ls)
    text = p.read_text(encoding="utf-8")
    assert "\ufffd" not in text


# ---------------- 回归：无有效时间戳不导致聚合错位 ----------------
def test_aggregate_by_period_drops_nat():
    df = pd.DataFrame({
        "timestamp": pd.to_datetime(["2023-01-01 00:00", None]),
        "theoretical_kwh": [100.0, 100.0],
        "loss_kwh": [10.0, 10.0],
        "loss_yuan": [3.9, 3.9],
        "loss_category": ["normal", "normal"],
    })
    out = LE.aggregate_by_period(df, "M")
    assert len(out) == 1
    assert out["loss_kwh"].sum() == pytest.approx(10.0)


def test_aggregate_empty_returns_columns():
    out = LE.aggregate_by_period(pd.DataFrame(), "D")
    assert list(out.columns) == ["period", "loss_kwh", "loss_yuan"]


# ---------------- 回归：残缺上传数据不崩溃 ----------------
def test_wind_loss_missing_columns_no_crash():
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=5, freq="h")})
    out = LE.compute_wind_loss(df)
    assert (out["loss_kwh"] == 0).all()


def test_pv_loss_missing_columns_no_crash():
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=5, freq="h")})
    out = LE.compute_pv_loss(df)
    assert (out["loss_kwh"] == 0).all()


# ---------------- 本轮：月度损失报表 ----------------
def test_monthly_loss_report_columns(wind_loss):
    out = LE.monthly_loss_report(wind_loss)
    assert list(out.columns) == LE.MONTHLY_REPORT_COLUMNS
    assert not out.empty


def test_monthly_loss_report_sum_matches_total(wind_loss):
    """月度损失电量之和 ≈ 总损失（月度四舍五入误差 < 1%）。"""
    out = LE.monthly_loss_report(wind_loss)
    total = float(wind_loss["loss_kwh"].sum())
    assert abs(float(out["loss_kwh"].sum()) - total) / max(total, 1e-6) < 0.01


def test_monthly_loss_report_top_category(wind_loss):
    """每行 top_category 必须来自合法标签或 none。"""
    out = LE.monthly_loss_report(wind_loss)
    allowed = set(C.LABELS) | {"none"}
    assert set(out["top_category"].unique()).issubset(allowed)


def test_monthly_loss_report_zero_loss_month():
    """零损失月：loss_kwh=0、loss_rate=0、top_category=none。"""
    df = pd.DataFrame({
        "timestamp": pd.to_datetime(["2023-01-15 00:00", "2023-02-15 00:00"]),
        "theoretical_kwh": [1000.0, 1000.0],
        "loss_kwh": [100.0, 0.0],
        "loss_yuan": [39.49, 0.0],
        "loss_category": ["shutdown", "normal"],
    })
    out = LE.monthly_loss_report(df)
    feb = out[out["period"] == "2023-02"].iloc[0]
    assert feb["loss_kwh"] == 0.0
    assert feb["loss_rate"] == 0.0
    assert feb["top_category"] == "none"


def test_monthly_loss_report_empty():
    out = LE.monthly_loss_report(pd.DataFrame())
    assert list(out.columns) == LE.MONTHLY_REPORT_COLUMNS
    assert out.empty


def test_html_report_contains_monthly_section(tmp_path, wind_loss):
    metrics = {"binary": {}, "multiclass": {}}
    ls = LE.loss_summary(wind_loss, "wind")
    monthly = LE.monthly_loss_report(wind_loss)
    p = RP.export_html_report(tmp_path / "rm.html", kpis={}, metrics=metrics,
                              loss_summary=ls, monthly_loss=monthly)
    assert "月度损失报表" in p.read_text(encoding="utf-8")
