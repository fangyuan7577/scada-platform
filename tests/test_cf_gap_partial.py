"""容量因子差距的小时数口径测试（v0.1.29）：部分年份数据不得把实际 CF 压到 1/29。

缺陷：`capacity_factor_gap` 的 `hours` 默认写死 8760，`cf_actual` 却只有 300/1000/2000 行实测功率，
导致 partial-year 数据上 gap 虚高、与同 summary 的「容量因子」自相矛盾。
"""
import numpy as np
import pandas as pd
import pytest

from src import config as C
from src import io_utils as IO
from src import metrics as M
from src import synth_data as SD
from src import wind_model as WM


def _clean(hours: int):
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(n_hours=hours), bounds=IO.WIND_BOUNDS)
    return df


@pytest.mark.parametrize("hours", [300, 1000, 2000, 8760])
def test_actual_cf_matches_direct_formula_on_partial_data(hours):
    """cf_actual 必须等于 ΣP/(额定×实际小时数)，而不是 ΣP/(额定×8760)。"""
    df = _clean(hours)
    g = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"])
    expected = float(df["power_kw"].sum() / (C.WIND_RATED_KW * len(df)))
    assert g["cf_actual"] == pytest.approx(round(expected, 4), abs=1.5e-4)
    assert g["cf_actual"] > 0.2          # 修复前 300 h 只有 0.0116


def test_gap_consistent_with_summary_cf(hours=None):
    """summary 的「容量因子差距」== 理论 CF − 容量因子（同一口径，不再自相矛盾）。"""
    for h in (300, 2000, 8760):
        df = _clean(h)
        s = WM.evaluate_wind(df)["summary"]
        assert s["容量因子差距"] == pytest.approx(s["理论容量因子"] - s["容量因子"], abs=1.5e-4)


def test_gap_ratio_reasonable_on_partial_data():
    """部分年份数据的损失率（gap/理论CF）应落在合理区间（≈10%-15%），不再虚高到 0.97。"""
    for h in (300, 1000, 2000, 8760):
        df = _clean(h)
        g = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"])
        assert 0.0 < g["gap_ratio"] < 0.25, (h, g)


def test_full_year_unchanged():
    """全年 8760 行结果与修复前一致（回归）：理论 CF≈0.2901、实际 0.2556、gap 0.0345。"""
    df = _clean(8760)
    g = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"])
    assert g["cf_theoretical"] == pytest.approx(0.2901, abs=5e-4)
    assert g["cf_actual"] == pytest.approx(0.2556, abs=5e-4)
    assert g["gap"] == pytest.approx(0.0345, abs=5e-4)
    assert g["gap_ratio"] == pytest.approx(0.119, abs=5e-3)


def test_explicit_hours_still_honoured():
    """显式传 hours 仍需被尊重（向后兼容的调用方式）；理论 CF 与 hours 无关。"""
    df = _clean(1000)
    a = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"], hours=1000.0)
    b = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"])
    assert a["cf_actual"] == pytest.approx(b["cf_actual"])
    assert a["cf_theoretical"] == pytest.approx(b["cf_theoretical"])
    # 显式传一个与数据长度不同的 hours 时，实际 CF 按调用者给的时长（原语义保持）
    c = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"], hours=500.0)
    assert c["cf_actual"] == pytest.approx(a["cf_actual"] * 2, rel=1e-3)
    assert c["cf_theoretical"] == pytest.approx(a["cf_theoretical"])


def test_gap_equals_theory_minus_actual_identity():
    """恒等式 gap = cf_theoretical − cf_actual（四舍五入误差内）。"""
    df = _clean(1500)
    g = WM.capacity_factor_gap(df["wind_speed"], df["power_kw"])
    assert g["gap"] == pytest.approx(g["cf_theoretical"] - g["cf_actual"], abs=1.5e-4)


def test_empty_still_safe():
    g = WM.capacity_factor_gap(np.array([]), np.array([]))
    assert g["cf_actual"] == 0.0
