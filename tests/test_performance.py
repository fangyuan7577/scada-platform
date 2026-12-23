"""性能去重（预计算结果传入）测试：等价性与去重验证。"""
import numpy as np
import pandas as pd
import pytest

from src import io_utils as IO
from src import wind_model as WM
from src import anomaly as AN
from src import loss_econ as LE
from src import synth_data as SD
from src import pipeline as PL


@pytest.fixture(scope="module")
def wind_full():
    df, _ = IO.clean_frame(SD.generate_wind_dataframe(), bounds=IO.WIND_BOUNDS)
    return IO.fill_missing(df, ["wind_speed", "power_kw", "rotor_rpm", "pitch_deg"], method="interpolate")


def test_detect_wind_ev_equivalence(wind_full):
    """传入预计算 ev 与不传，pred_label 应完全一致（优化不改变结果）。"""
    ev = WM.evaluate_wind(wind_full)
    a = AN.detect_wind(wind_full)
    b = AN.detect_wind(wind_full, ev=ev)
    assert (a["pred_label"].to_numpy() == b["pred_label"].to_numpy()).all()
    assert np.allclose(a["anomaly_score"].to_numpy(), b["anomaly_score"].to_numpy())


def test_compute_wind_loss_ev_equivalence(wind_full):
    ev = WM.evaluate_wind(wind_full)
    det = AN.detect_wind(wind_full, ev=ev)
    a = LE.compute_wind_loss(det)
    b = LE.compute_wind_loss(det, ev=ev)
    assert np.allclose(a["loss_kwh"].to_numpy(), b["loss_kwh"].to_numpy())


def test_pipeline_calls_evaluate_wind_once(wind_full, monkeypatch):
    """pipeline 内 evaluate_wind 只应被调用一次（去重生效）。"""
    calls = {"n": 0}
    orig = WM.evaluate_wind

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(WM, "evaluate_wind", counting)
    monkeypatch.setattr(AN.WM, "evaluate_wind", counting)
    monkeypatch.setattr(LE.WM, "evaluate_wind", counting)
    PL.run_wind_pipeline(wind_full)
    assert calls["n"] == 1


def test_pipeline_metrics_floor_after_dedup(wind_full):
    """去重后指标不回归（风电 F1≥0.98，损失与基线一致）。"""
    r = PL.run_wind_pipeline(wind_full)
    assert r["metrics"]["binary"]["f1"] >= 0.98
    assert abs(r["loss_summary"]["总损失电量_kWh"] - 505553.0) < 1.0
