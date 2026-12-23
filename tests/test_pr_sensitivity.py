"""光伏 PR 温度系数灵敏度测试（v0.1.23）。"""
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
              "spread_pp", "n_samples"]:
        assert k in s


def test_sensitivity_monotonic(pv_full):
    """γ 越负 → 组温越高时折减越强 → 期望 PR 越低，故单调不增。"""
    s = PM.pr_temp_sensitivity(pv_full)
    assert s["gamma_-0.003"] >= s["gamma_-0.004"] >= s["gamma_-0.005"]


def test_sensitivity_spread_range(pv_full):
    s = PM.pr_temp_sensitivity(pv_full)
    assert 0.1 <= s["spread_pp"] <= 5.0
    assert s["n_samples"] > 0


def test_sensitivity_delta_base_zero(pv_full):
    s = PM.pr_temp_sensitivity(pv_full)
    assert s["delta_pp_vs_base"]["gamma_-0.004"] == 0.0


def test_sensitivity_empty():
    s = PM.pr_temp_sensitivity(pd.DataFrame())
    assert s["spread_pp"] == 0.0
    assert s["n_samples"] == 0
