"""数据清洗与风电模型测试。"""
import numpy as np
import pandas as pd
import pytest

from src import io_utils as IO
from src import wind_model as WM
from src import metrics as M
from src import synth_data as SD
from src import config as C


@pytest.fixture(scope="module")
def wind_clean():
    df = SD.generate_wind_dataframe(n_hours=1000)
    clean, q = IO.clean_frame(df, bounds=IO.WIND_BOUNDS)
    return clean, q


# ---------------- 清洗 ----------------
def test_clean_sorts_time():
    df = pd.DataFrame({
        "timestamp": ["2023-01-01 03:00", "2023-01-01 01:00", "2023-01-01 02:00"],
        "power_kw": [1, 2, 3],
    })
    out, _ = IO.clean_frame(df)
    assert list(out["timestamp"]) == sorted(out["timestamp"])


def test_clean_removes_duplicates():
    df = pd.DataFrame({
        "timestamp": ["2023-01-01 00:00", "2023-01-01 00:00"],
        "turbine_id": ["A", "A"],
        "power_kw": [1, 2],
    })
    out, q = IO.clean_frame(df)
    assert len(out) == 1
    assert q.n_duplicates == 1


def test_clean_out_of_range_to_nan():
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=3, freq="h"),
        "power_kw": [100.0, -50.0, 99999.0],
    })
    out, q = IO.clean_frame(df, bounds={"power_kw": (0, 2000)})
    assert np.isnan(out.loc[1, "power_kw"])
    assert np.isnan(out.loc[2, "power_kw"])
    assert q.n_out_of_range == 2


def test_quality_summary_fields(wind_clean):
    _, q = wind_clean
    d = q.as_dict()
    assert d["记录数"] > 0
    assert "缺失率" in d
    assert "状态计数" in d


def test_fill_missing_interpolate():
    df = pd.DataFrame({"x": [1.0, np.nan, np.nan, 4.0]})
    out = IO.fill_missing(df, ["x"], method="interpolate")
    assert not out["x"].isna().any()


def test_basic_stats():
    df = pd.DataFrame({"x": [1, 2, 3, 4]})
    s = IO.basic_stats(df, "x")
    assert s["count"] == 4
    assert s["mean"] == 2.5


# ---------------- 风电 ----------------
def test_make_bins_step():
    edges = WM.make_bins(0.5, 25.0)
    assert edges[0] == 0.0
    assert abs(edges[1] - 0.5) < 1e-9
    assert edges[-1] == 25.0


def test_wind_power_curve_regions():
    speeds = np.array([0, 2, 3, 7.5, 12, 20, 26])
    power = SD.wind_power_curve(speeds)
    assert power[0] == 0 and power[1] == 0        # 切入前
    assert power[3] > 0 and power[3] < C.WIND_RATED_KW
    assert power[4] == C.WIND_RATED_KW            # 额定
    assert power[6] == 0                          # 切出后


def test_bin_power_curve_columns(wind_clean):
    clean, _ = wind_clean
    table = WM.bin_power_curve(clean)
    for col in ["bin_center", "power_mean", "power_median", "count", "power_std"]:
        assert col in table.columns
    assert len(table) > 0


def test_capacity_factor_bounds(wind_clean):
    clean, _ = wind_clean
    cf = M.capacity_factor(clean["power_kw"], C.WIND_RATED_KW)
    assert 0.0 <= cf <= 1.0


def test_equivalent_hours():
    power = np.full(100, 1000.0)
    assert M.equivalent_full_load_hours(power, 2000.0) == pytest.approx(50.0)


def test_capacity_factor_zero_rated():
    assert M.capacity_factor([1, 2, 3], 0.0) == 0.0


def test_evaluate_wind_summary(wind_clean):
    clean, _ = wind_clean
    res = WM.evaluate_wind(clean)
    assert "容量因子" in res["summary"]
    assert "功率曲线R2" in res["summary"]
    assert res["summary"]["容量因子"] >= 0


def test_theoretical_power_interp(wind_clean):
    clean, _ = wind_clean
    res = WM.evaluate_wind(clean)
    curve = res["curve"]
    theo = WM.theoretical_power(np.array([0.0, 12.0, 30.0]), curve)
    assert theo[0] == 0.0
    assert theo[2] == 0.0  # 超出范围归零


def test_r2_perfect():
    y = np.array([1.0, 2.0, 3.0, 4.0])
    assert M.r2_score_np(y, y) == pytest.approx(1.0)


def test_deviation_summary(wind_clean):
    clean, _ = wind_clean
    res = WM.evaluate_wind(clean)
    dev = WM.deviation_summary(res["residuals"])
    assert "residual_mean" in dev
    assert 0.0 <= dev["underperform_ratio"] <= 1.0


# ---------------- 回归：缺必要列不崩溃 ----------------
def test_evaluate_wind_missing_columns():
    df = pd.DataFrame({"timestamp": pd.date_range("2023-01-01", periods=5, freq="h"),
                       "power_kw": [0, 100, 200, 300, 400]})
    res = WM.evaluate_wind(df)
    assert res["bin_table"].empty
    assert res["summary"] == {}


# ---------------- 回归：上传 schema 校验 ----------------
def test_validate_schema_wind_ok():
    df = pd.DataFrame({"timestamp": [], "wind_speed": [], "power_kw": []})
    assert IO.validate_schema(df, "wind") == []


def test_validate_schema_wind_missing():
    df = pd.DataFrame({"timestamp": [], "power_kw": []})
    assert IO.validate_schema(df, "wind") == ["wind_speed"]


def test_validate_schema_pv_missing():
    df = pd.DataFrame({"timestamp": [], "poa": []})
    assert IO.validate_schema(df, "pv") == ["ac_power_kw"]


def test_clean_frame_missing_time_raises():
    df = pd.DataFrame({"x": [1, 2, 3]})
    with pytest.raises(ValueError):
        IO.clean_frame(df)


# ---------------- 回归：脏 CSV 健壮读取 ----------------
def test_read_csv_robust_bom():
    raw = b"\xef\xbb\xbftimestamp,wind_speed,power_kw\n2023-01-01 00:00,8,600\n"
    df = IO.read_csv_robust(raw)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]
    assert len(df) == 1


def test_read_csv_robust_column_spaces():
    raw = b"timestamp , wind_speed , power_kw \n2023-01-01 00:00,8,600\n"
    df = IO.read_csv_robust(raw)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]


def test_read_csv_robust_semicolon():
    raw = b"timestamp;wind_speed;power_kw\n2023-01-01 00:00;8;600\n"
    df = IO.read_csv_robust(raw)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]
    assert len(df) == 1


def test_read_csv_robust_tab():
    raw = b"timestamp\twind_speed\tpower_kw\n2023-01-01 00:00\t8\t600\n"
    df = IO.read_csv_robust(raw)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]


def test_read_csv_robust_gbk_chinese_headers():
    raw = "时间,风速,功率\n2023-01-01 00:00,8,600\n".encode("gbk")
    df = IO.read_csv_robust(raw)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]
    assert IO.validate_schema(df, "wind") == []


def test_apply_column_aliases_no_conflict():
    df = pd.DataFrame({"timestamp": [], "风速": [], "power_kw": []})
    out = IO.apply_column_aliases(df)
    # power_kw 已存在，避免与"功率"别名冲突，只映射风速
    assert "wind_speed" in out.columns


# ---------------- 本轮：分箱质量诊断 ----------------
def test_bin_quality_full_year_coverage(wind_clean):
    clean, _ = wind_clean  # 1000 行
    res = WM.evaluate_wind(clean)
    bq = WM.bin_quality(res["bin_table"])
    assert set(bq.keys()) == {"n_bins", "empty_bins", "low_count_bins", "coverage"}
    assert 0.0 <= bq["coverage"] <= 1.0
    assert bq["n_bins"] >= 0 and bq["empty_bins"] >= 0 and bq["low_count_bins"] >= 0


def test_bin_quality_empty_table():
    bq = WM.bin_quality(pd.DataFrame())
    assert bq["n_bins"] == 0
    assert bq["coverage"] == 0.0
    assert bq["empty_bins"] > 0   # 有效区间应有箱数


def test_bin_quality_all_empty_boxes():
    """构造只有切入以下箱的表：有效区间内无样本 → 覆盖率为 0。"""
    table = pd.DataFrame({
        "bin_center": [0.25, 0.75, 1.25],
        "power_mean": [0.0, 0.0, 0.0],
        "power_median": [0.0, 0.0, 0.0],
        "count": [5, 5, 5],
        "power_std": [0.0, 0.0, 0.0],
    })
    bq = WM.bin_quality(table)
    assert bq["coverage"] == 0.0


def test_bin_quality_low_count_flag():
    table = pd.DataFrame({
        "bin_center": [3.25, 3.75, 4.25],
        "power_mean": [10.0, 20.0, 30.0],
        "power_median": [10.0, 20.0, 30.0],
        "count": [2, 50, 100],
        "power_std": [1.0, 1.0, 1.0],
    })
    bq = WM.bin_quality(table, min_count=10)
    assert bq["low_count_bins"] == 1


def test_evaluate_wind_summary_has_quality_keys(wind_clean):
    clean, _ = wind_clean
    s = WM.evaluate_wind(clean)["summary"]
    assert "分箱覆盖率" in s and "低样本箱数" in s and "空箱数" in s
    # 向后兼容：旧键仍在
    assert "容量因子" in s and "功率曲线R2" in s and "总分箱数" in s


def test_bin_quality_config_constant():
    from src import config as C
    assert C.WIND_BIN_MIN_COUNT == 10
