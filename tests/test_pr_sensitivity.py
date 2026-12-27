"""光伏 PR 温度系数灵敏度测试（v0.1.23；不可得口径 v0.1.33）。

v0.1.33：不可得（缺 module_temp / poa、空输入、全夜间、全 NaN）时不再返回全 0 字典，
而是 gamma_* / spread_pp = None、n_samples = 0、available = False；可用时数值与 v0.1.23 完全一致。
"""
import numpy as np
import pandas as pd
import pytest

from src import pv_model as PM
from src import synth_data as SD
from src import io_utils as IO


@pytest.fixture(scope="module")
def pv_full():
    df, _ = IO.clean_frame(SD.generate_pv_dataframe(), bounds=IO.PV_BOUNDS)
    return df


def test_sensitivity_keys(pv_full):
    s = PM.pr_temp_sensitivity(pv_full)
    for k in ["gamma_-0.003", "gamma_-0.004", "gamma_-0.005", "delta_pp_vs_base",
              "spread_pp", "n_samples", "available"]:
        assert k in s


def test_sensitivity_monotonic(pv_full):
    """γ 越负 → 组温越高时折减越强 → 期望 PR 越低，故单调不增。"""
    s = PM.pr_temp_sensitivity(pv_full)
    assert s["gamma_-0.003"] >= s["gamma_-0.004"] >= s["gamma_-0.005"]


def test_sensitivity_spread_range(pv_full):
    s = PM.pr_temp_sensitivity(pv_full)
    assert 0.1 <= s["spread_pp"] <= 5.0
    assert s["n_samples"] > 0
    assert s["available"] is True


def test_sensitivity_delta_base_zero(pv_full):
    s = PM.pr_temp_sensitivity(pv_full)
    assert s["delta_pp_vs_base"]["gamma_-0.004"] == 0.0


def test_sensitivity_full_year_values_unchanged(pv_full):
    """完整列全年：三档数值与 v0.1.23 实测完全一致（禁止回归）。"""
    s = PM.pr_temp_sensitivity(pv_full)
    assert s["gamma_-0.003"] == pytest.approx(0.9027, abs=5e-5)
    assert s["gamma_-0.004"] == pytest.approx(0.8899, abs=5e-5)
    assert s["gamma_-0.005"] == pytest.approx(0.8772, abs=5e-5)
    assert s["spread_pp"] == pytest.approx(2.543, abs=5e-4)
    assert s["n_samples"] == 3890


def test_sensitivity_empty_is_unavailable():
    """空输入：不可得 → gamma/spread 为 None、n_samples=0、available=False（不是 0.0）。"""
    s = PM.pr_temp_sensitivity(pd.DataFrame())
    assert s["available"] is False
    assert s["spread_pp"] is None
    assert s["gamma_-0.003"] is None and s["gamma_-0.004"] is None and s["gamma_-0.005"] is None
    assert s["n_samples"] == 0
    assert s["delta_pp_vs_base"] == {}


def test_sensitivity_missing_module_temp_is_unavailable(pv_full):
    """缺 module_temp：不可得 → None（此前返回全 0，看板显示 0.00 百分点）。"""
    s = PM.pr_temp_sensitivity(pv_full.drop(columns=["module_temp"]))
    assert s["available"] is False
    assert s["spread_pp"] is None
    assert s["gamma_-0.004"] is None
    assert s["n_samples"] == 0


def test_sensitivity_missing_poa_is_unavailable(pv_full):
    s = PM.pr_temp_sensitivity(pv_full.drop(columns=["poa"]))
    assert s["available"] is False
    assert s["spread_pp"] is None


def test_sensitivity_night_only_is_unavailable():
    """全夜间（poa=0）：没有白天有效样本 → 不可得，不是 0.0。"""
    ts = pd.date_range("2023-01-01", periods=48, freq="h")
    df = pd.DataFrame({"timestamp": ts, "poa": np.zeros(48), "module_temp": np.full(48, 10.0)})
    s = PM.pr_temp_sensitivity(df)
    assert s["available"] is False
    assert s["spread_pp"] is None
    assert s["n_samples"] == 0


def test_sensitivity_all_nan_is_unavailable(pv_full):
    """全部 NaN：同样不可得。"""
    work = pv_full.copy()
    work["poa"] = np.nan
    work["module_temp"] = np.nan
    s = PM.pr_temp_sensitivity(work)
    assert s["available"] is False and s["spread_pp"] is None


def test_sensitivity_partial_nan_still_available(pv_full):
    """部分 NaN 但仍有白天有效样本：可用，且 n_samples 等于有效样本数。"""
    work = pv_full.copy()
    work.loc[work.index[:100], "module_temp"] = np.nan
    s = PM.pr_temp_sensitivity(work)
    assert s["available"] is True
    assert s["n_samples"] > 0
    assert s["spread_pp"] is not None


def test_sensitivity_non_numeric_strings_is_unavailable(pv_full):
    """poa / module_temp 全为非数值文本 → to_numeric 全 NaN → 不可得。"""
    work = pv_full.copy()
    work["poa"] = "bad"
    work["module_temp"] = "bad"
    s = PM.pr_temp_sensitivity(work)
    assert s["available"] is False and s["spread_pp"] is None
