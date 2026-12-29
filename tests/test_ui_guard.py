"""看板输入守卫测试（纯函数，离线可测）。"""
import numpy as np
import pandas as pd
import pytest

from src import ui_guard as UG
from src import config as C


def _good(n=100):
    return pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=n, freq="h"),
        "wind_speed": np.linspace(3, 12, n),
        "power_kw": np.linspace(100, 1500, n),
    })


def test_empty_df_blocked():
    problems = UG.check_analysis_inputs(pd.DataFrame(), "wind")
    assert problems
    assert not UG.is_usable(pd.DataFrame(), "wind")


def test_missing_columns_blocked():
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=10, freq="h"),
                       "power_kw": [1] * 10})
    problems = UG.check_analysis_inputs(df, "wind")
    assert any("缺少必需列" in p and "wind_speed" in p for p in problems)
    assert not UG.is_usable(df, "wind")


def test_too_few_rows_warns_but_usable():
    df = _good(5)
    problems = UG.check_analysis_inputs(df, "wind")
    assert any("样本过少" in p for p in problems)
    # 仅样本过少/跨度不足为提示，不算阻断
    assert UG.is_usable(df, "wind")


def test_good_input_passes():
    df = _good(100)
    assert UG.check_analysis_inputs(df, "wind") == []
    assert UG.is_usable(df, "wind")


def test_bad_timestamp_blocked():
    df = pd.DataFrame({"timestamp": ["x", "y"], "wind_speed": [5, 6], "power_kw": [1, 2]})
    problems = UG.check_analysis_inputs(df, "wind")
    assert any("时间列无有效值" in p for p in problems)
    assert not UG.is_usable(df, "wind")


def test_pv_kind_required_columns():
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=50, freq="h"),
                       "poa": np.linspace(0, 800, 50)})
    problems = UG.check_analysis_inputs(df, "pv")
    assert any("ac_power_kw" in p for p in problems)


def test_constants_from_config():
    assert UG.MIN_ROWS_WARN == C.MIN_ROWS_WARN
    assert UG.MIN_DAYS_WARN == C.MIN_DAYS_WARN


# --- 必需列整列无有效数值：看板须阻断（与 CLI 同判据） ---

def _blanked(kind, col, n=100):
    if kind == "wind":
        df = _good(n)
    else:
        df = pd.DataFrame({
            "timestamp": pd.date_range("2023-01-01", periods=n, freq="h"),
            "poa": np.linspace(0, 800, n),
            "ac_power_kw": np.linspace(0, 500, n),
        })
    df[col] = np.nan
    return df


def test_all_nan_power_blocked():
    df = _blanked("wind", "power_kw")
    problems = UG.check_analysis_inputs(df, "wind")
    assert any("无有效数值" in p and "power_kw" in p for p in problems)
    assert not UG.is_usable(df, "wind")


def test_all_nan_windspeed_blocked():
    df = _blanked("wind", "wind_speed")
    problems = UG.check_analysis_inputs(df, "wind")
    assert any("无有效数值" in p and "wind_speed" in p for p in problems)
    assert not UG.is_usable(df, "wind")


def test_all_nan_pv_poa_blocked():
    df = _blanked("pv", "poa")
    problems = UG.check_analysis_inputs(df, "pv")
    assert any("无有效数值" in p and "poa" in p for p in problems)
    assert not UG.is_usable(df, "pv")


def test_partial_nan_still_usable():
    df = _good(100)
    df.loc[df.index[:5], "power_kw"] = np.nan
    assert UG.check_analysis_inputs(df, "wind") == []
    assert UG.is_usable(df, "wind")


def test_cli_and_guard_share_empty_judgement():
    # 同一份「整列全 NaN」数据，io_utils.empty_required_cols 与 ui_guard 判据一致
    from src import io_utils as IO
    df = _blanked("wind", "power_kw")
    assert IO.empty_required_cols(df, "wind") == ["power_kw"]
    assert any("power_kw" in p for p in UG.check_analysis_inputs(df, "wind"))
