"""异常按月汇总测试（v0.1.17）。"""
import numpy as np
import pandas as pd
import pytest

from src import metrics as M
from src import synth_data as SD
from src import io_utils as IO
from src import anomaly as AN
from src import config as C


@pytest.fixture(scope="module")
def wind_det():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return AN.detect_wind(df)


def test_anomaly_by_month_columns(wind_det):
    t = M.anomaly_by_month(wind_det, labels=C.LABELS)
    assert "month" in t.columns
    for lab in C.LABELS:
        assert lab in t.columns


def test_anomaly_by_month_sum_equals_records(wind_det):
    """各列计数之和应等于参与统计的记录数。"""
    t = M.anomaly_by_month(wind_det, labels=C.LABELS)
    total = int(t.drop(columns=["month"]).to_numpy().sum())
    assert total == len(wind_det)


def test_anomaly_by_month_empty():
    assert M.anomaly_by_month(pd.DataFrame()).empty
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=3)})
    assert M.anomaly_by_month(df).empty   # 无 pred_label


def test_anomaly_by_month_across_months():
    ts = pd.concat([pd.Series(pd.date_range("2023-01-01", periods=10, freq="h")),
                    pd.Series(pd.date_range("2023-02-01", periods=10, freq="h"))], ignore_index=True)
    df = pd.DataFrame({"timestamp": ts,
                       "pred_label": ["normal"] * 15 + ["shutdown"] * 5})
    t = M.anomaly_by_month(df)
    assert len(t) == 2
    assert t.loc[t["month"] == "2023-01", "normal"].sum() == 10
    assert t.loc[t["month"] == "2023-02", "shutdown"].sum() == 5


def test_anomaly_by_month_ignores_nat():
    df = pd.DataFrame({"timestamp": pd.to_datetime(["2023-01-01", None]),
                       "pred_label": ["normal", "shutdown"]})
    t = M.anomaly_by_month(df)
    assert int(t.drop(columns=["month"]).to_numpy().sum()) == 1
