"""异常诊断误报控制与归因统计测试（v0.1.12）。"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import metrics as M
from src import synth_data as SD
from src import io_utils as IO
from src import config as C


@pytest.fixture(scope="module")
def pv_det():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return AN.detect_pv(df)


@pytest.fixture(scope="module")
def wind_det():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    return AN.detect_wind(df)


def test_attribution_summary_structure(wind_det):
    a = AN.attribution_summary(wind_det)
    assert set(["tp", "fp", "fn", "precision", "recall", "per_class"]).issubset(a.keys())
    assert set(C.LABELS).issubset(a["per_class"].keys())


def test_attribution_sum_tp_fp_fn_equals_total(wind_det):
    """TP+FP+FN 应等于（异常真实∪异常预测）的并集规模，且均非负。"""
    a = AN.attribution_summary(wind_det)
    yt = (wind_det["true_label"] != "normal")
    yp = (wind_det["pred_label"] != "normal")
    union = int((yt | yp).sum())
    assert a["tp"] + a["fp"] + a["fn"] == union
    assert a["tp"] >= 0 and a["fp"] >= 0 and a["fn"] >= 0


def test_attribution_empty_without_labels():
    assert AN.attribution_summary(pd.DataFrame()) == {}
    df = pd.DataFrame({"pred_label": ["normal", "shutdown"]})
    assert AN.attribution_summary(df) == {}


def test_pv_precision_floor(pv_det):
    """光伏误报控制后 precision 应≥0.95（真实计算）。"""
    b = M.binary_metrics(pv_det["true_label"], pv_det["pred_label"])
    assert b["precision"] >= 0.95
    assert b["f1"] >= 0.95


def test_pv_normal_not_misjudged_as_drift(pv_det):
    """正常样本被误判为漂移的数量应很少（温度归一化后应≈0）。"""
    fp = ((pv_det["true_label"] == "normal") & (pv_det["pred_label"] == "sensor_drift")).sum()
    assert fp <= 5


def test_pv_drift_recall_not_regressed(pv_det):
    mc = M.multiclass_metrics(pv_det["true_label"], pv_det["pred_label"], labels=C.LABELS)
    assert mc["per_class_recall"]["sensor_drift"] >= 0.46
    assert mc["per_class_recall"]["underperform"] >= 0.98


def test_wind_metrics_floor(wind_det):
    b = M.binary_metrics(wind_det["true_label"], wind_det["pred_label"])
    assert b["precision"] >= 0.99 and b["f1"] >= 0.98


def test_temp_normalized_config_constant():
    assert hasattr(C, "PV_DRIFT_YIELD_RATIO")
    assert abs(C.PV_DRIFT_YIELD_RATIO - 0.90) < 1e-9
