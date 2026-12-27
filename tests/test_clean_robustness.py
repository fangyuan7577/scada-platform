"""数据清洗鲁棒性测试（v0.1.24）：脏数值、无效时间行、路径分隔符。

覆盖真实上传场景：数值列混入字符串/非法文本、时间列部分无法解析、分号分隔文件。
断言按正确行为写：可解析的数值转成数值型，无法解析的置 NaN 并显式计数，不静默丢行也不崩溃。
"""
import numpy as np
import pandas as pd
import pytest

from src import io_utils as IO
from src import report as RP
from src import config as C


def _dirty_frame():
    return pd.DataFrame({
        "timestamp": ["2023-01-01 02:00", "bad-time", "2023/01/01 01:00", "2023-01-01 00:00"],
        "wind_speed": ["8.5", "bad", "9", "bad"],
        "power_kw": ["--", "--", "700", "500"],
    })


def test_dirty_numeric_strings_do_not_crash_and_are_coerced():
    """字符串数值应转为 float 且保持原值；不再抛 TypeError。"""
    out, q = IO.clean_frame(_dirty_frame(), bounds=IO.WIND_BOUNDS)
    assert pd.api.types.is_numeric_dtype(out["wind_speed"])
    assert pd.api.types.is_numeric_dtype(out["power_kw"])
    assert len(out) == 3                      # 仅无效时间行被剔除
    assert q.n_invalid_time == 1
    # 按时间排序后第 2 行（01:00）的字符串风速 "9" 已转成 float 9.0
    assert out.loc[1, "wind_speed"] == pytest.approx(9.0)
    assert out.loc[0, "power_kw"] == pytest.approx(500.0)


def test_invalid_numeric_text_becomes_nan_and_is_counted():
    """'bad' / '--' 置 NaN 并计入数值无效数；不静默当 0。"""
    out, q = IO.clean_frame(_dirty_frame(), bounds=IO.WIND_BOUNDS)
    assert q.n_invalid_numeric == 2           # 有效行里的 wind_speed 'bad' + power_kw '--'
    # 无效文本必须为 NaN（不能静默变 0 当正常数值参与计算）
    assert out["power_kw"].isna().sum() == 1
    assert out["wind_speed"].isna().sum() == 1
    assert out.loc[out["power_kw"].isna(), "timestamp"].dt.hour.tolist() == [2]


def test_invalid_numeric_count_only_after_time_filter():
    """无效时间行不进入后续统计：数值无效数只统计保留下来的行。"""
    df = pd.DataFrame({
        "timestamp": ["2023-01-01 00:00", "not-a-time", "2023-01-01 02:00"],
        "wind_speed": ["bad", "bad", "8"],
        "power_kw": ["500", "500", "600"],
    })
    out, q = IO.clean_frame(df)
    assert q.n_invalid_time == 1
    assert q.n_invalid_numeric == 1


def test_mixed_time_formats_are_parsed():
    """同一列混用 '-' 与 '/' 日期格式：有效行全部保留，不被整列变 NaT。"""
    out, q = IO.clean_frame(_dirty_frame(), bounds=IO.WIND_BOUNDS)
    assert q.n_invalid_time == 1
    assert list(out["timestamp"].dt.strftime("%m-%d %H")) == ["01-01 00", "01-01 01", "01-01 02"]


def test_missing_rate_denominator_uses_valid_rows():
    """缺失率按清洗后有效行计算，无效时间行不稀释缺失率。"""
    _, q = IO.clean_frame(_dirty_frame(), bounds=IO.WIND_BOUNDS)
    assert q.missing_rate["power_kw"] == pytest.approx(1 / 3, abs=1e-4)
    assert q.missing_rate["wind_speed"] == pytest.approx(1 / 3, abs=1e-4)


def test_path_semicolon_and_gbk_same_as_bytes(tmp_path):
    """文件路径读取与 bytes 读取口径一致：分号分隔 + GBK 中文表头都能识别。"""
    p = tmp_path / "semi_gbk.csv"
    p.write_bytes("时间;风速;功率\n2023-01-01 00:00;8;600\n2023-01-01 01:00;9;700\n".encode("gbk"))
    df_path = IO.read_csv_robust(p)
    df_bytes = IO.read_csv_robust(p.read_bytes())
    assert list(df_path.columns) == ["timestamp", "wind_speed", "power_kw"]
    assert df_path.equals(df_bytes)


def test_path_tab_delimiter(tmp_path):
    p = tmp_path / "tab.csv"
    p.write_text("timestamp\twind_speed\tpower_kw\n2023-01-01 00:00\t8\t600\n", encoding="utf-8")
    df = IO.read_csv_robust(p)
    assert list(df.columns) == ["timestamp", "wind_speed", "power_kw"]
    assert len(df) == 1


def test_clean_valid_data_unchanged_and_new_counters_zero():
    """正常数据清洗结果不变，新增计数为 0（不回归）。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=5, freq="h"),
        "wind_speed": [1.0, 2.0, 3.0, 4.0, 5.0],
        "power_kw": [0.0, 0.0, 10.0, 100.0, 400.0],
    })
    out, q = IO.clean_frame(df, bounds=IO.WIND_BOUNDS)
    assert len(out) == 5
    assert q.n_invalid_time == 0 and q.n_invalid_numeric == 0
    assert q.n_out_of_range == 0


def test_out_of_range_still_counted_after_numeric_coercion():
    """越限计数不回退：字符串数值越限后置 NaN 并计数。"""
    df = pd.DataFrame({
        "timestamp": pd.date_range("2023-01-01", periods=3, freq="h"),
        "wind_speed": ["8", "999", "-5"],
        "power_kw": ["600", "700", "800"],
    })
    out, q = IO.clean_frame(df, bounds=IO.WIND_BOUNDS)
    assert q.n_out_of_range == 2
    assert out["wind_speed"].isna().sum() == 2
    assert q.n_invalid_numeric == 0


def test_quality_summary_dict_and_report_expose_new_counters():
    """质量摘要 dict 与两列质量报告都包含新增计数项。"""
    _, q = IO.clean_frame(_dirty_frame(), bounds=IO.WIND_BOUNDS)
    d = q.as_dict()
    assert d["时间无效行"] == 1 and d["数值无效置NaN数"] == 2
    frame = RP.quality_csv_frame(q)
    labels = set(frame["指标"])
    assert "时间无效行" in labels and "数值无效置NaN数" in labels


def test_pipeline_runs_on_dirty_numeric_strings():
    """脏数据经清洗后可进入风电主流程（不再因 dtype 崩溃）。"""
    from src import synth_data as SD
    from src import pipeline as PL

    df = SD.generate_wind_dataframe(n_hours=300)
    df["wind_speed"] = df["wind_speed"].astype(str)
    df.loc[df.index[5], "wind_speed"] = "N/A"
    res = PL.run_wind_pipeline(df)
    assert len(res["df"]) == 300
    assert res["quality"].n_invalid_numeric == 1
    assert res["metrics"]["binary"]["f1"] > 0.7
    assert C.LABELS[0] == "normal"
