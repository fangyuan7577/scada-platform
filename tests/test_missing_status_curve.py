"""缺 status 列时的稳健功率曲线拟合测试（v0.1.34，经用户授权改 wind_model.py）。

缺陷：evaluate_wind 的 filter_operating 只在 status 列存在时按 status==0 过滤；缺 status 时
限电/欠性能/停机样本全部进入分箱中位数 → 曲线被压偏（max |Δ| 20.9 kW）、R² 0.9694→0.9263，无降级标记。
修法：缺 status → 残差迭代筛掉显著偏低点（resid < −0.15·P_rated，与欠性能判据同源）再拟合，
返回 degraded=["status"]；有 status 时逐行不变。
"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import pipeline as PL
from src import synth_data as SD
from src import wind_model as WM


@pytest.fixture(scope="module")
def wind_full():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    return df


@pytest.fixture(scope="module")
def wind_nostatus(wind_full):
    return wind_full.drop(columns=["status"])


def test_robust_fit_functions_and_markers(wind_full, wind_nostatus):
    ev_full = WM.evaluate_wind(wind_full)
    ev_ns = WM.evaluate_wind(wind_nostatus)
    assert ev_full.get("degraded") == []
    assert ev_ns.get("degraded") == ["status"]
    assert "曲线拟合样本数" in ev_ns["summary"]
    assert "曲线拟合样本数" in ev_full["summary"]


def test_with_status_curve_unchanged(wind_full):
    """有 status：仍走 filter_operating 原路径，拟合样本数 = status==0 且功率>0 = 6616。"""
    ev = WM.evaluate_wind(wind_full)
    assert ev["summary"]["曲线拟合样本数"] == 6616
    assert ev["summary"]["功率曲线R2"] == pytest.approx(0.9694, abs=5e-4)
    assert ev["curve"]["theoretical_kw"].max() == pytest.approx(2000.0)


def test_nostatus_robust_curve_close_to_full_curve(wind_full, wind_nostatus):
    """无 status 的稳健曲线接近完整列曲线（旧实现 max |Δ| 20.9 kW）。"""
    a = WM.evaluate_wind(wind_full)["curve"].set_index("bin_center")["theoretical_kw"]
    b = WM.evaluate_wind(wind_nostatus)["curve"].set_index("bin_center")["theoretical_kw"]
    diff = (a - b).abs()
    assert diff.max() <= 6.0           # 实测 4.47；旧实现 20.9
    assert diff.mean() <= 1.0          # 实测 0.73；旧实现 2.18


def test_nostatus_r2_improves_and_reported_consistently(wind_nostatus):
    """缺 status 时通过字段说明拟合口径：R² 基于内点（0.9946），不再用被污染的全量 R² 0.9263。"""
    ev = WM.evaluate_wind(wind_nostatus)
    assert ev["summary"]["功率曲线R2"] >= 0.985
    assert ev["summary"]["曲线拟合样本数"] > 0
    assert ev["summary"]["曲线拟合样本数"] < ev["summary"]["运行样本数"]


def test_robust_fit_drops_outliers_and_keeps_curve(wind_nostatus):
    """内点应为「残差不太负」的点；至少筛掉一批明显被压低的点（315-320 左右）。"""
    r = WM.fit_robust_curve(wind_nostatus)
    keep = r["keep_mask"]
    assert keep.sum() < len(wind_nostatus)
    assert r["curve"]["theoretical_kw"].max() > 0
    # 被筛掉的点不应包含「实测明显高于理论」（容差 30 kW）
    theo = WM.theoretical_power(wind_nostatus["wind_speed"].to_numpy(float), r["curve"])
    resid = wind_nostatus["power_kw"].to_numpy(float) - theo
    dropped = ~keep.to_numpy() & wind_nostatus["power_kw"].notna().to_numpy() & (wind_nostatus["power_kw"] > 0).to_numpy()
    assert resid[dropped].max() <= 30.0


def test_robust_fit_does_not_drop_all_points():
    """极端：所有功率都减半 → 首轮 R² 极低，但算法不能筛到空（必须返回可用曲线，不崩）。"""
    w = SD.generate_wind_dataframe(n_hours=500).drop(columns=["status"])
    w = w.assign(power_kw=w["power_kw"] * 0.5)
    ev = WM.evaluate_wind(w)
    assert not ev["curve"].empty
    assert np.isfinite(ev["summary"]["功率曲线R2"])
    assert ev["summary"]["曲线拟合样本数"] > 0


def test_all_zero_power_no_status_is_safe():
    """全 0 功率：没有可拟合样本 → 空曲线、不崩、不误报曲线。"""
    w = SD.generate_wind_dataframe(n_hours=100).drop(columns=["status"])
    w = w.assign(power_kw=0.0)
    ev = WM.evaluate_wind(w)
    assert ev["curve"].empty
    assert ev["summary"]["曲线拟合样本数"] == 0


def test_robust_fit_handles_non_default_and_duplicate_index():
    """稳健拟合不能依赖 RangeIndex（用户上传的索引可能是任意值/重复）。"""
    w = SD.generate_wind_dataframe(n_hours=500).drop(columns=["status"])
    base = WM.evaluate_wind(w)["summary"]["功率曲线R2"]
    shifted = w.copy()
    shifted.index = shifted.index + 1000
    assert WM.evaluate_wind(shifted)["summary"]["功率曲线R2"] == pytest.approx(base, abs=1e-9)
    shuffled = w.sample(frac=1, random_state=1)
    assert WM.evaluate_wind(shuffled)["summary"]["功率曲线R2"] == pytest.approx(base, abs=1e-9)


def test_nostatus_detection_uses_improved_curve(wind_full, wind_nostatus):
    """缺 status 的 pipeline：曲线污染修复后损失回到与完整列同量级（504,686 vs 505,553）。"""
    r = PL.run_wind_pipeline(wind_nostatus)
    assert "status" in r["degraded"]
    assert r["kpis"]["功率曲线R2"] >= 0.985
    assert abs(r["loss_summary"]["总损失电量_kWh"] - 505553.0) < 3000  # 旧 491,822
    # 缺状态码的能力边界不变：curtailment 判据不可用
    mc = r["metrics"]["multiclass"]
    assert mc["per_class_recall"]["curtailment"] == 0.0
    assert mc["per_class_recall"]["sensor_drift"] >= 0.55


def test_full_cols_pipeline_metrics_and_loss_unchanged(wind_full):
    """有 status：全流程指标/损失逐项与基线一致。"""
    r = PL.run_wind_pipeline(wind_full)
    assert r["metrics"]["binary"]["f1"] == pytest.approx(0.9823, abs=5e-4)
    assert abs(r["loss_summary"]["总损失电量_kWh"] - 505553.0) < 1.0
    assert r["degraded"] == []
    assert r["kpis"]["曲线拟合样本数"] == 6616


def test_robust_fit_never_uses_true_label(wind_full):
    """稳健拟合只按残差筛点，不使用 true_label（去掉该列后结果一致）。"""
    a = WM.evaluate_wind(wind_full.drop(columns=["status"]))
    b = WM.evaluate_wind(wind_full.drop(columns=["status", "true_label"]))
    assert np.allclose(a["curve"]["theoretical_kw"], b["curve"]["theoretical_kw"])
    assert a["summary"]["曲线拟合样本数"] == b["summary"]["曲线拟合样本数"]
    assert a["summary"]["功率曲线R2"] == b["summary"]["功率曲线R2"]


def test_fit_robust_curve_schema():
    """返回结构固定：table/curve/keep_mask。"""
    w = SD.generate_wind_dataframe(n_hours=300).drop(columns=["status"])
    r = WM.fit_robust_curve(w)
    assert set(r.keys()) == {"table", "curve", "keep_mask"}
    assert isinstance(r["keep_mask"], pd.Series)
    assert len(r["keep_mask"]) == len(w)
