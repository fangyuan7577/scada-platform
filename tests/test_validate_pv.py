"""光伏 PR 对标验证测试：两套口径对比与偏差门限。"""
import numpy as np
import pandas as pd
import pytest

from src import validate_pv as VP
from src import pv_model as PM
from src import synth_data as SD
from src import io_utils as IO
from src import config as C


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


def test_compare_pr_columns(pv_full):
    out = VP.compare_pr(pv_full)
    for c in ["timestamp", "poa", "ac_power_kw", "pr_ours", "pr_ref", "abs_diff"]:
        assert c in out.columns


def test_analytical_pr_is_independent(pv_full):
    """解析 PR 只依赖辐照/温度，不读 AC：改 AC 不应改变 pr_ref。"""
    a = VP.analytical_pr(pv_full)
    df2 = pv_full.copy()
    df2["ac_power_kw"] = 0.0
    b = VP.analytical_pr(df2)
    assert np.allclose(a, b, equal_nan=True)


def test_analytical_pr_value_formula(pv_full):
    """解析 PR = 温度修正 × 逆变器效率 × (1−系统损失)，无温度修正时约 0.94。"""
    pr = VP.analytical_pr(pv_full)
    valid = pr[np.isfinite(pr)]
    assert valid.size > 0
    # 应在合理区间（温度系数可能略抬/略降）
    assert valid.min() > 0.6 and valid.max() < 1.1


def test_daily_compare_columns(pv_full):
    out = VP.daily_compare_pr(pv_full)
    assert list(out.columns) == VP.DAILY_DEVIATION_COLUMNS
    assert len(out) > 300


def test_daily_deviation_within_threshold(pv_full):
    """日聚合 PR 偏差主验收：平均绝对偏差 < 0.02（2 个百分点）。"""
    daily = VP.daily_compare_pr(pv_full)
    s = VP.deviation_summary(daily)
    assert s["n_samples"] > 300
    assert s["mean_abs_diff"] < 0.02


def test_compare_pr_empty():
    out = VP.compare_pr(pd.DataFrame())
    assert out.empty
    assert "pr_ours" in out.columns


def test_daily_compare_missing_columns():
    out = VP.daily_compare_pr(pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=3)}))
    assert out.empty
    assert list(out.columns) == VP.DAILY_DEVIATION_COLUMNS


def test_export_deviation_csv(tmp_path, pv_full):
    daily = VP.daily_compare_pr(pv_full)
    p = VP.export_deviation_csv(daily, tmp_path / "pv_pr_deviation.csv")
    assert p.exists()
    df = pd.read_csv(p)
    assert "abs_diff" in df.columns
