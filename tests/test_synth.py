"""合成数据生成器测试：可复现、字段完整、故障比例合理。"""
import pandas as pd
import pytest

from src import synth_data as SD
from src import config as C


@pytest.fixture(scope="module")
def wind_df():
    return SD.generate_wind_dataframe()


@pytest.fixture(scope="module")
def pv_df():
    return SD.generate_pv_dataframe()


def test_wind_row_count(wind_df):
    assert len(wind_df) == C.N_HOURS


def test_pv_row_count(pv_df):
    assert len(pv_df) == C.N_HOURS


def test_wind_columns(wind_df):
    expected = {"timestamp", "turbine_id", "wind_speed", "power_kw", "pitch_deg",
                "rotor_rpm", "ambient_temp", "status", "true_label"}
    assert expected.issubset(set(wind_df.columns))


def test_pv_columns(pv_df):
    expected = {"timestamp", "plant_id", "ghi", "poa", "module_temp",
                "dc_power_kw", "ac_power_kw", "inverter_status", "true_label"}
    assert expected.issubset(set(pv_df.columns))


def test_reproducible_same_seed():
    a = SD.generate_wind_dataframe(seed=123, n_hours=500)
    b = SD.generate_wind_dataframe(seed=123, n_hours=500)
    pd.testing.assert_frame_equal(a, b)


def test_different_seed_differs():
    a = SD.generate_wind_dataframe(seed=1, n_hours=500)
    b = SD.generate_wind_dataframe(seed=2, n_hours=500)
    assert not a["power_kw"].equals(b["power_kw"])


def test_label_enum(wind_df):
    assert set(wind_df["true_label"].unique()).issubset(set(C.LABELS))


def test_wind_label_ratio(wind_df):
    fr = wind_df["true_label"].value_counts(normalize=True)
    assert 0.80 <= fr.get("normal", 0) <= 0.90
    assert fr.get("curtailment", 0) < 0.10
    assert fr.get("shutdown", 0) < 0.08


def test_power_within_bounds(wind_df):
    assert (wind_df["power_kw"] >= 0).all()
    assert (wind_df["power_kw"] <= C.WIND_RATED_KW * 1.05).all()


def test_pv_power_nonneg(pv_df):
    assert (pv_df["ac_power_kw"] >= 0).all()
    assert (pv_df["dc_power_kw"] >= 0).all()


def test_pv_night_zero(pv_df):
    night = pv_df[pv_df["ghi"] <= 0]
    assert (night["ac_power_kw"] == 0).all()


def test_shutdown_zero_power(wind_df):
    sd = wind_df[wind_df["true_label"] == "shutdown"]
    assert (sd["power_kw"] == 0).all()
    assert (sd["status"] == C.STATUS_SHUTDOWN).all()


def test_generate_all_writes_files(tmp_path):
    SD.generate_all(n_hours=200, out_dir=tmp_path)
    assert (tmp_path / "sample_wind.csv").exists()
    assert (tmp_path / "sample_pv.csv").exists()


def test_time_index_hourly():
    idx = SD.build_time_index(24)
    assert len(idx) == 24
    assert (idx[1] - idx[0]) == pd.Timedelta(hours=1)
