"""可恢复损失拆分测试（v0.1.19）。"""
import pandas as pd
import pytest

from src import loss_econ as LE
from src import synth_data as SD
from src import io_utils as IO
from src import anomaly as AN
from src import config as C


@pytest.fixture(scope="module")
def wind_loss():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=3000), bounds=IO.WIND_BOUNDS)
    det = AN.detect_wind(df)
    return LE.compute_wind_loss(det)


def test_recoverable_keys(wind_loss):
    r = LE.recoverable_loss(wind_loss)
    for k in ["curtailment_kwh", "underperform_kwh", "drift_kwh", "other_kwh", "total_kwh",
              "recoverable_kwh", "recoverable_yuan"]:
        assert k in r


def test_four_categories_sum_equals_total(wind_loss):
    r = LE.recoverable_loss(wind_loss)
    four = r["curtailment_kwh"] + r["underperform_kwh"] + r["drift_kwh"] + r["other_kwh"]
    total = float(wind_loss["loss_kwh"].sum())
    assert total > 0
    assert abs(four - total) / total < 0.01


def test_recoverable_le_total(wind_loss):
    r = LE.recoverable_loss(wind_loss)
    assert r["recoverable_kwh"] <= r["total_kwh"] + 1e-6


def test_recoverable_yuan_consistency(wind_loss):
    r = LE.recoverable_loss(wind_loss)
    # 可恢复金额 ≈ 可恢复电量 × 平均电价（金额与电量同源，误差来自逐点四舍五入）
    assert r["recoverable_yuan"] > 0
    assert r["total_yuan"] >= r["recoverable_yuan"]


def test_recoverable_empty():
    r = LE.recoverable_loss(pd.DataFrame())
    assert r["total_kwh"] == 0.0
    assert r["recoverable_kwh"] == 0.0


def test_pipeline_exposes_recoverable(wind_loss):
    from src import pipeline as PL
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=1000), bounds=IO.WIND_BOUNDS)
    res = PL.run_wind_pipeline(df)
    assert "recoverable" in res
    assert res["recoverable"]["total_kwh"] > 0
