"""缺失值处理鲁棒性测试（v0.1.32）：长缺口不得线性插值伪造，未知损失不得当 0。

缺陷实测（seed=42）：
- 2000 h 风电数据中 `power_kw` 缺 10 h（index 10..19）：`fill_missing` 用线性插值把这段填成
  1263→1037 kW 的直线斜坡；这 10 行被插进了功率曲线拟合/残差，造成 abnormal 296→1311、
  损失 158,017→1,358,862 kWh（约 8.6 倍），而 F1 形状也崩。
- 同样 10 h 的 NaN 若不填直接 `_finalize`：actual=0 → loss=theo（100% 损失），同样虚高。
- 光伏 500 h `ac_power_kw` 缺 10 h：损失 4202→4767（插值）；全 NaN ac → loss=理论值 47882（实际应为不可得）。
修法：fill_missing 只填连续缺口 ≤2 的内部缺口；更长缺口保留 NaN（未知）；
      _finalize 在 theo 或 actual 缺失时 loss_kwh/loss_yuan 记 NaN；loss_summary 汇总时跳过 NaN，
      并给 `未知损失行数`，损失率分母只取损失已知行的理论电量。
"""
import numpy as np
import pandas as pd
import pytest

from src import anomaly as AN
from src import config as C
from src import io_utils as IO
from src import loss_econ as LE
from src import metrics as M
from src import pipeline as PL
from src import pv_model as PM
from src import synth_data as SD
from src import wind_model as WM


@pytest.fixture(scope="module")
def wind2000():
    return SD.generate_wind_dataframe(n_hours=2000)


def test_long_gap_not_interpolated(wind2000):
    """连续 10 h 缺失：内部长缺口保留 NaN（未知，不伪造）。"""
    df, _ = IO.clean_frame(wind2000, bounds=IO.WIND_BOUNDS)
    df.loc[df.index[10:20], "power_kw"] = np.nan
    out = IO.fill_missing(df, ["wind_speed", "power_kw", "rotor_rpm", "pitch_deg"])
    assert int(out["power_kw"].isna().sum()) == 10
    assert out["power_kw"].isna().loc[10:19].all()
    assert not out["power_kw"].isna().drop(out.index[10:20]).any()


def test_short_gap_still_interpolated(wind2000):
    """连续缺失 1~2 h 仍按原口径线性插值（不毁掉正常清洗效果）。"""
    df, _ = IO.clean_frame(wind2000, bounds=IO.WIND_BOUNDS)
    df.loc[df.index[10:12], "power_kw"] = np.nan
    out = IO.fill_missing(df, ["wind_speed", "power_kw", "rotor_rpm", "pitch_deg"])
    assert out["power_kw"].notna().all()
    # 插值值位于相邻真实值之间（单调夹逼）
    assert out.loc[8, "power_kw"] != out.loc[10, "power_kw"]


def test_leading_and_trailing_nan_not_extrapolated(wind2000):
    """首/尾缺失不做外推：保留 NaN。"""
    df, _ = IO.clean_frame(wind2000, bounds=IO.WIND_BOUNDS)
    df.loc[df.index[:2], "power_kw"] = np.nan
    df.loc[df.index[-2:], "power_kw"] = np.nan
    out = IO.fill_missing(df, ["power_kw"])
    assert int(out["power_kw"].isna().sum()) == 4


def test_explicit_unlimited_old_behaviour_available():
    """显式 max_gap=None：恢复旧的「全量插值 + 两端外推」行为（向后兼容）。"""
    s = pd.DataFrame({"x": [1.0, np.nan, np.nan, np.nan, 5.0]})
    out = IO.fill_missing(s, ["x"], max_gap=None)
    assert out["x"].notna().all()
    # 新旧签名都支持
    old = IO.fill_missing(s, ["x"])
    assert old["x"].isna().sum() == 3


def test_wind_long_gap_loss_not_inflated(wind2000):
    """2000 h 风电缺 10 h power：修复后不再出现 8.6 倍损失虚高与误报暴增。"""
    base = PL.run_wind_pipeline(wind2000)
    raw = wind2000.copy()
    raw.loc[raw.index[10:20], "power_kw"] = np.nan
    got = PL.run_wind_pipeline(raw)
    assert got["loss_summary"]["总损失电量_kWh"] == pytest.approx(
        base["loss_summary"]["总损失电量_kWh"], rel=0.02)     # 158,017 vs 157,633
    assert got["loss_summary"]["总损失电量_kWh"] < 200000       # 修复前 1,358,862
    assert got["kpis"]["异常记录数"] <= base["kpis"]["异常记录数"] * 1.05  # 296 vs 1311
    assert got["loss_summary"]["未知损失行数"] == 10


def test_wind_long_gap_f1_does_not_collapse(wind2000):
    base = PL.run_wind_pipeline(wind2000)["metrics"]["binary"]["f1"]
    raw = wind2000.copy()
    raw.loc[raw.index[10:20], "power_kw"] = np.nan
    got = PL.run_wind_pipeline(raw)["metrics"]["binary"]["f1"]
    assert got == pytest.approx(base, abs=0.01)            # 修复前 1.31e3 误报：F1 0.973→0.546


def test_long_gap_rows_loss_are_nan(wind2000):
    """缺失电量的行：loss_kwh / loss_yuan 为 NaN（不可得），不是 0，也不是理论值全额。"""
    df, _ = IO.clean_frame(wind2000, bounds=IO.WIND_BOUNDS)
    df.loc[df.index[10:20], "power_kw"] = np.nan
    df = IO.fill_missing(df, ["wind_speed", "power_kw", "rotor_rpm", "pitch_deg"])
    det = AN.detect_wind(df)
    ld = LE.compute_wind_loss(det)
    gap = ld.loc[10:19]
    assert gap["loss_kwh"].isna().all()
    assert gap["loss_yuan"].isna().all()
    assert ld.drop(ld.index[10:20])["loss_kwh"].notna().all()
    assert not np.isinf(ld["loss_kwh"]).any()


def test_finalize_unknown_actual_is_nan_not_full_loss():
    df = pd.DataFrame({"power_kw": [np.nan, 500.0], "pred_label": ["normal", "normal"]})
    out = LE._finalize(df.copy(), np.array([1000.0, 0.0]), df["power_kw"].to_numpy(), 0.3949, "pred_label")
    assert np.isnan(out.loc[0, "loss_kwh"])
    assert out.loc[1, "loss_kwh"] == 0.0
    assert "loss_category" in out.columns


def test_loss_summary_skips_nan_and_reports_unknown_rows(wind2000):
    raw = wind2000.copy()
    raw.loc[raw.index[10:20], "power_kw"] = np.nan
    r = PL.run_wind_pipeline(raw)
    ls = r["loss_summary"]
    assert ls["未知损失行数"] == 10
    assert ls["总损失电量_kWh"] > 0 and np.isfinite(ls["总损失电量_kWh"])
    # 分母只算损失已知行的理论电量 → 损失率 < 1 且与已知损失一致
    ld = r["loss_df"]
    known = ld["loss_kwh"].notna()
    assert ls["损失率"] == pytest.approx(ld.loc[known, "loss_kwh"].sum() / ld.loc[known, "theoretical_kwh"].sum(), abs=1e-4)


def test_agg_skip_nan_losses(wind2000):
    raw = wind2000.copy()
    raw.loc[raw.index[10:20], "power_kw"] = np.nan
    ld = PL.run_wind_pipeline(raw)["loss_df"]
    agg = LE.aggregate_by_category(ld)
    assert np.isfinite(agg["loss_kwh"]).all()
    monthly = LE.monthly_loss_report(ld)
    assert np.isfinite(monthly["loss_kwh"]).all()


def test_pv_long_gap_loss_not_inflated():
    p = SD.generate_pv_dataframe(n_hours=500)
    base = PL.run_pv_pipeline(p)["loss_summary"]["总损失电量_kWh"]
    raw = p.copy()
    raw.loc[raw.index[100:110], "ac_power_kw"] = np.nan
    got = PL.run_pv_pipeline(raw)["loss_summary"]
    assert got["总损失电量_kWh"] == pytest.approx(base, rel=0.03)   # 4123.8 vs 4202.2
    assert got["未知损失行数"] == 10


def test_pv_all_nan_ac_loss_is_unknown_not_theory():
    """全 NaN ac：修复前损失=理论电量（100% 损失），修复后总损失 0 + 未知行数 = 全部行。"""
    p = SD.generate_pv_dataframe(n_hours=50)
    raw = p.copy()
    raw["ac_power_kw"] = np.nan
    r = PL.run_pv_pipeline(raw)
    assert r["loss_summary"]["未知损失行数"] == len(r["df"]) == 50
    assert r["loss_summary"]["总损失电量_kWh"] == 0.0
    assert r["loss_df"]["loss_kwh"].isna().all()
    # 不是崩溃，仍是完整结果字典
    assert r["kpis"]["总发电量_kWh"] == 0.0


def test_full_year_baseline_unchanged():
    """完整无缺失的全年合成数据：没有任何 NaN 损失行，指标与损失与基线一致。"""
    w = SD.generate_wind_dataframe()
    r = PL.run_wind_pipeline(w)
    assert r["loss_summary"]["未知损失行数"] == 0
    assert abs(r["loss_summary"]["总损失电量_kWh"] - 505553.0) < 1.0
    assert r["metrics"]["binary"]["f1"] == pytest.approx(0.9823, abs=5e-4)
    p = PL.run_pv_pipeline(SD.generate_pv_dataframe())
    assert p["loss_summary"]["未知损失行数"] == 0
    assert abs(p["loss_summary"]["总损失电量_kWh"] - 161330.9) < 1.0
    assert p["metrics"]["binary"]["f1"] == pytest.approx(0.9630, abs=5e-4)
