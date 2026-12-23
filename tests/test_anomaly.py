"""异常检测测试：输出与指标计算。"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import metrics as M
from src import synth_data as SD
from src import io_utils as IO
from src import config as C


@pytest.fixture(scope="module")
def wind_det():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=2000), bounds=IO.WIND_BOUNDS)
    return df, AN.detect_wind(df)


@pytest.fixture(scope="module")
def pv_det():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(n_hours=2000), bounds=IO.PV_BOUNDS)
    return df, AN.detect_pv(df)


def test_wind_detect_columns(wind_det):
    _, out = wind_det
    assert "pred_label" in out.columns
    assert "anomaly_score" in out.columns


def test_wind_pred_enum(wind_det):
    _, out = wind_det
    assert set(out["pred_label"].unique()).issubset(set(C.LABELS))


def test_does_not_use_true_label_feature(wind_det):
    """删除 true_label 后检测结果应完全一致（证明未泄漏为特征）。"""
    df, out = wind_det
    df2 = df.drop(columns=["true_label"])
    out2 = AN.detect_wind(df2)
    assert (out["pred_label"].to_numpy() == out2["pred_label"].to_numpy()).all()


def test_wind_detects_shutdown(wind_det):
    df, out = wind_det
    sd = out[df["true_label"] == "shutdown"]
    if len(sd):
        assert (sd["pred_label"] == "shutdown").mean() > 0.8


def test_wind_binary_f1_reasonable(wind_det):
    _, out = wind_det
    m = M.binary_metrics(out["true_label"], out["pred_label"])
    assert m["f1"] > 0.7


# ---------------- 本轮：sensor_drift 召回提升 ----------------
def test_wind_masked_drift_detected():
    """状态正常 + 功率≈0 + 测量风速过切入 + 转速≈0：判漂移（非停机）。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=40, freq="h"),
        "wind_speed": np.full(40, 4.2),
        "power_kw": np.zeros(40),
        "rotor_rpm": np.zeros(40),
        "status": np.full(40, C.STATUS_NORMAL),
    })
    out = AN.detect_wind(df)
    assert (out["pred_label"] == "sensor_drift").mean() > 0.9


def test_wind_true_shutdown_not_drift():
    """真停机（status==2）功率≈0 转速≈0 仍判停机，不被漂移规则误判。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=40, freq="h"),
        "wind_speed": np.full(40, 8.0),
        "power_kw": np.zeros(40),
        "rotor_rpm": np.zeros(40),
        "status": np.full(40, C.STATUS_SHUTDOWN),
    })
    out = AN.detect_wind(df)
    assert (out["pred_label"] == "shutdown").all()


def test_pv_underperform_pr_margin_from_config():
    """配置常量存在且用于光伏欠性能/漂移判据（阈值可追溯）。"""
    assert hasattr(C, "PV_UNDER_PR_MARGIN")
    assert abs(C.PV_UNDER_PR_MARGIN - 0.20) < 1e-9
    assert hasattr(C, "DRIFT_WS_RESID_MPS")
    assert hasattr(C, "PV_DRIFT_DCY_RATIO")


def test_pv_detect_true_label_symmetry():
    """删除 true_label 后光伏预测完全一致（禁泄漏回归）。"""
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(n_hours=800), bounds=IO.PV_BOUNDS)
    a = AN.detect_pv(df)
    b = AN.detect_pv(df.drop(columns=["true_label"]))
    assert (a["pred_label"].to_numpy() == b["pred_label"].to_numpy()).all()


def test_pv_detect_columns(pv_det):
    _, out = pv_det
    assert "pred_label" in out.columns
    assert "anomaly_score" in out.columns


def test_pv_binary_f1_reasonable(pv_det):
    _, out = pv_det
    m = M.binary_metrics(out["true_label"], out["pred_label"])
    assert m["f1"] > 0.7


def test_anomaly_score_range(wind_det):
    _, out = wind_det
    s = out["anomaly_score"]
    assert (s >= 0).all() and (s <= 1.0 + 1e-9).all()


def test_binary_metrics_perfect():
    yt = ["normal", "normal", "shutdown", "curtailment"]
    yp = ["normal", "normal", "shutdown", "curtailment"]
    m = M.binary_metrics(yt, yp)
    assert m["f1"] == pytest.approx(1.0)


def test_binary_metrics_all_wrong():
    yt = ["normal", "normal", "normal", "normal"]
    yp = ["shutdown", "shutdown", "shutdown", "shutdown"]
    m = M.binary_metrics(yt, yp)
    assert m["recall"] == 0.0


def test_multiclass_metrics_keys():
    yt = ["normal", "shutdown", "underperform"]
    yp = ["normal", "shutdown", "underperform"]
    m = M.multiclass_metrics(yt, yp)
    assert m["macro_f1"] == pytest.approx(1.0)
    assert "per_class_recall" in m


def test_confusion_shape():
    yt = ["normal", "shutdown", "curtailment"]
    yp = ["normal", "shutdown", "normal"]
    cm = M.confusion(yt, yp, labels=["normal", "shutdown", "curtailment"])
    assert cm.shape == (3, 3)


def test_evaluate_detection_structure(wind_det):
    _, out = wind_det
    res = M.evaluate_detection(out, labels=C.LABELS)
    assert "binary" in res and "multiclass" in res
    assert isinstance(res["confusion"], pd.DataFrame)


def test_detect_dispatch_unknown():
    with pytest.raises(ValueError):
        AN.detect(pd.DataFrame(), "unknown")


# ---------------- 回归：空输入指标不崩溃 ----------------
def test_binary_metrics_empty():
    m = M.binary_metrics([], [])
    assert m["f1"] == 0.0
    assert m["support_anomaly"] == 0


def test_multiclass_metrics_empty():
    m = M.multiclass_metrics([], [])
    assert m["macro_f1"] == 0.0
    assert m["per_class_recall"] == {}


def test_confusion_empty():
    cm = M.confusion([], [])
    assert isinstance(cm, pd.DataFrame)
    assert cm.empty


def test_evaluate_detection_skips_nan_pred():
    df = pd.DataFrame({
        "true_label": ["normal", "shutdown", "underperform"],
        "pred_label": ["normal", None, "underperform"],
    })
    res = M.evaluate_detection(df)
    # 含 NaN 预测的行被剔除，仅保留 2 条有效记录
    assert res["confusion"].to_numpy().sum() == 2


# ---------------- 回归：上传数据缺可选列不崩溃 ----------------
def test_wind_detect_missing_optional_columns():
    """仅含 wind_speed / power_kw 时不应因缺 rotor_rpm 崩溃。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=30, freq="h"),
        "wind_speed": np.linspace(0, 15, 30),
        "power_kw": np.linspace(0, 1500, 30),
    })
    out = AN.detect_wind(df)
    assert "pred_label" in out.columns
    assert len(out) == 30


def test_wind_detect_missing_required_column():
    """缺 wind_speed 时优雅返回全 normal，不抛 KeyError。"""
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=5, freq="h"),
                       "power_kw": [0, 0, 0, 0, 0]})
    out = AN.detect_wind(df)
    assert (out["pred_label"] == "normal").all()


def test_pv_detect_missing_optional_columns():
    """仅含 poa / ac_power_kw（缺 ghi、dc）时不应崩溃。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=24, freq="h"),
        "poa": np.linspace(0, 800, 24),
        "ac_power_kw": np.linspace(0, 600, 24),
    })
    out = AN.detect_pv(df)
    assert "pred_label" in out.columns
    assert len(out) == 24


def test_pv_detect_missing_required_column():
    """缺 ac_power_kw 时优雅返回全 normal。"""
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=5, freq="h"),
                       "poa": [0, 1, 2, 3, 4]})
    out = AN.detect_pv(df)
    assert (out["pred_label"] == "normal").all()


def test_full_year_wind_metrics_floor():
    """全年合成数据（seed=42）真实计算：风电 drift 召回≥0.75 且 F1 不低于 0.97。

    指标为真实计算，用于防止后续改动静默退化；若阈值依赖数据变化需同步调整假设。
    """
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    out = AN.detect_wind(df)
    mc = M.multiclass_metrics(out["true_label"], out["pred_label"], labels=C.LABELS)
    b = M.binary_metrics(out["true_label"], out["pred_label"])
    assert mc["per_class_recall"]["sensor_drift"] >= 0.75
    assert b["f1"] >= 0.97


def test_full_year_pv_f1_floor():
    """全年合成数据（seed=42）真实计算：光伏二分类 F1 不低于 0.93、drift 召回≥0.40。"""
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    out = AN.detect_pv(df)
    mc = M.multiclass_metrics(out["true_label"], out["pred_label"], labels=C.LABELS)
    b = M.binary_metrics(out["true_label"], out["pred_label"])
    assert b["f1"] >= 0.93
    assert mc["per_class_recall"]["sensor_drift"] >= 0.40
