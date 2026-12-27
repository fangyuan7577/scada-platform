"""跨平台确定性：转速-风速一致性插值不得依赖 np.argsort 的相等元素顺序（v0.1.36）。

根因（本地 Windows 与 GitHub Actions Linux 同一代码、同一锁定依赖）：
`anomaly._interp_curve` 先 `np.argsort(x_ref)` 再 `np.interp`。参考 x=rotor_rpm 有大量重复值
（满发 15.0 rpm 533 个点），np.argsort 默认不保证相等元素的相对顺序跨平台一致 →
同一 rpm 在不同平台插到不同的 ws 值 → ws_resid 不同 → 3 条样本（2023-08-13 20:00 等）预测标签翻转 →
风电 drift 召回 0.80（Win）vs 0.7943（Linux）、F1 0.9823 vs 0.9819。
修法：同一 x 的多个 y 先取均值，再以唯一升序 x 插值 → 跨平台唯一结果。完整列全年数值回到基线（与 Windows 相同）。
"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import synth_data as SD


def test_interp_duplicate_x_uses_mean_and_is_order_independent():
    """同一 x 的多个 y 取均值；参考点顺序打乱结果不变；与 NaN 容忍。"""
    x = np.array([2.0, 1.0, 2.0, 2.0, 3.0])
    y = np.array([10.0, 0.0, 20.0, 30.0, 40.0])
    got = AN._interp_curve(x, y, np.array([1.0, 2.0, 2.5, 3.0]))
    assert got == pytest.approx([0.0, 20.0, 30.0, 40.0])      # x=2 的均值 = (10+20+30)/3 = 20
    for perm in ([4, 3, 2, 1, 0], [0, 3, 1, 4, 2]):
        again = AN._interp_curve(x[perm], y[perm], np.array([1.0, 2.0, 2.5, 3.0]))
        assert again == pytest.approx(got)


def test_interp_empty_reference_returns_nan():
    out = AN._interp_curve(np.array([]), np.array([]), np.array([1.0, 2.0]))
    assert np.isnan(out).all()


def test_interp_nan_y_ignored_in_mean():
    x = np.array([1.0, 1.0, 2.0])
    y = np.array([np.nan, 4.0, 8.0])
    out = AN._interp_curve(x, y, np.array([1.0, 1.5]))
    assert out == pytest.approx([4.0, 6.0])


def test_repeated_rpm_gives_stable_ws_resid():
    """重复 rpm 下 ws_resid 必须由「均值曲线」唯一决定，不随参考点顺序变化。"""
    df = SD.generate_wind_dataframe(n_hours=3000)
    df.loc[df.index[:3], "status"] = 0
    df = df[(df["status"] == 0) & (df["power_kw"] > 0) & (df["rotor_rpm"] > 1) & (df["rotor_rpm"] < 16.5)].copy()
    rpm = df["rotor_rpm"].to_numpy(float)
    ws = df["wind_speed"].to_numpy(float)
    a = AN._interp_curve(rpm, ws, rpm)
    perm = np.random.default_rng(0).permutation(len(rpm))
    b = AN._interp_curve(rpm[perm], ws[perm], rpm)
    assert np.allclose(a, b)
    assert np.unique(rpm).size < len(rpm)            # 确有重复 rpm


def test_full_year_wind_metrics_match_baseline():
    """全年完整列：跨平台确定性修复后回到基线 F1 0.9823 / drift 0.80 / normal→drift 11。"""
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    out = AN.detect_wind(df)
    b = M.binary_metrics(out["true_label"], out["pred_label"])
    mc = M.multiclass_metrics(out["true_label"], out["pred_label"], labels=C.LABELS)
    assert b["f1"] == pytest.approx(0.9823, abs=5e-4)
    assert b["precision"] == pytest.approx(0.9915, abs=5e-4)
    assert mc["macro_f1"] == pytest.approx(0.9712, abs=5e-4)
    assert mc["per_class_recall"]["sensor_drift"] == pytest.approx(0.80, abs=1e-9)
    n_fp = int(((out["true_label"] == "normal") & (out["pred_label"] == "sensor_drift")).sum())
    assert n_fp == 11
    assert int((out["pred_label"] == "sensor_drift").sum()) == 151
    assert out["pred_label"].value_counts().to_dict()["normal"] == 7470
