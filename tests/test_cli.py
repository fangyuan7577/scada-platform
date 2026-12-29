"""CLI 命令行入口测试（v0.1.18）。"""
import json
from pathlib import Path

import pytest

from src import cli


def _make_csv(tmp_path, kind="wind", n=300):
    from src import synth_data as SD
    if kind == "wind":
        df = SD.generate_wind_dataframe(n_hours=n)
    else:
        df = SD.generate_pv_dataframe(n_hours=n)
    p = tmp_path / f"{kind}.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    return str(p)


def test_parser_subcommands():
    p = cli.build_parser()
    args = p.parse_args(["analyze", "--kind", "wind", "--csv", "x.csv"])
    assert args.kind == "wind" and args.func is cli.cmd_analyze
    args2 = p.parse_args(["report", "--kind", "pv", "--csv", "y.csv", "--out", "o"])
    assert args2.func is cli.cmd_report


def test_analyze_returns_metrics(tmp_path, capsys):
    csv = _make_csv(tmp_path, "wind", 300)
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert "f1" in out and "loss_kwh" in out
    assert out["records"] == 300


def test_report_generates_files(tmp_path, capsys):
    csv = _make_csv(tmp_path, "pv", 300)
    outdir = tmp_path / "rep"
    rc = cli.main(["report", "--kind", "pv", "--csv", csv, "--out", str(outdir)])
    assert rc == 0
    assert (outdir / "summary_pv.csv").exists()
    assert (outdir / "anomaly_pv.csv").exists()
    assert (outdir / "report_pv.html").exists()


def test_synth_writes_csv(tmp_path, capsys):
    out = tmp_path / "d"
    rc = cli.main(["synth", "--kind", "all", "--hours", "24", "--out", str(out)])
    assert rc == 0
    assert (out / "sample_wind.csv").exists()
    assert (out / "sample_pv.csv").exists()


def test_analyze_missing_file_nonzero(capsys):
    rc = cli.main(["analyze", "--kind", "wind", "--csv", "definitely_missing.csv"])
    assert rc == 2
    out = capsys.readouterr().out
    assert "error" in out


# --- 缺必需列：CLI 必须失败退出，不得输出「看似正常的全 0 结果」 ---

def _write_dropped(tmp_path, kind, drop_col, n=200):
    from src import synth_data as SD
    df = (SD.generate_wind_dataframe if kind == "wind" else SD.generate_pv_dataframe)(n_hours=n)
    df = df.drop(columns=[drop_col])
    p = tmp_path / f"{kind}_no_{drop_col}.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    return str(p)


def test_analyze_wind_missing_required_col_exit2(tmp_path, capsys):
    csv = _write_dropped(tmp_path, "wind", "power_kw")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 2
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "error"
    assert "power_kw" in out["error"]


def test_analyze_pv_missing_required_col_exit2(tmp_path, capsys):
    csv = _write_dropped(tmp_path, "pv", "poa")
    rc = cli.main(["analyze", "--kind", "pv", "--csv", csv])
    assert rc == 2
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "error"
    assert "poa" in out["error"]


def test_analyze_missing_col_no_result_json(tmp_path, capsys):
    csv = _write_dropped(tmp_path, "wind", "wind_speed")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 2
    out = capsys.readouterr().out
    # 不得出现结果 JSON 字段
    assert '"f1"' not in out and "loss_kwh" not in out
    assert "wind_speed" in out


def test_report_missing_col_no_files(tmp_path, capsys):
    csv = _write_dropped(tmp_path, "pv", "ac_power_kw")
    outdir = tmp_path / "rep_missing"
    rc = cli.main(["report", "--kind", "pv", "--csv", csv, "--out", str(outdir)])
    assert rc == 2
    # 不得写出任何报告文件
    assert not (outdir / "summary_pv.csv").exists()
    assert not (outdir / "anomaly_pv.csv").exists()
    assert not (outdir / "report_pv.html").exists()
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "error" and "ac_power_kw" in out["error"]


def test_normal_csv_still_ok(tmp_path, capsys):
    csv = _make_csv(tmp_path, "wind", 300)
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["records"] == 300 and out["degraded"] == []


# --- 必需列存在但整列无有效数值：不得静默输出 0 损失 / 假指标 ---

def _write_blanked(tmp_path, kind, col, n=50):
    from src import synth_data as SD
    df = (SD.generate_wind_dataframe if kind == "wind" else SD.generate_pv_dataframe)(n_hours=n)
    df[col] = float("nan")
    p = tmp_path / f"{kind}_blank_{col}.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    return str(p)


def test_analyze_wind_all_nan_power_exit2(tmp_path, capsys):
    csv = _write_blanked(tmp_path, "wind", "power_kw")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 2
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "error" and "power_kw" in out["error"]


def test_analyze_wind_all_nan_windspeed_exit2(tmp_path, capsys):
    csv = _write_blanked(tmp_path, "wind", "wind_speed")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", csv])
    assert rc == 2
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["status"] == "error" and "wind_speed" in out["error"]


def test_analyze_pv_all_nan_poa_exit2(tmp_path, capsys):
    csv = _write_blanked(tmp_path, "pv", "poa")
    rc = cli.main(["analyze", "--kind", "pv", "--csv", csv])
    assert rc == 2
    out = capsys.readouterr().out
    assert "poa" in out and '"loss_kwh"' not in out


def test_report_all_nan_no_files(tmp_path, capsys):
    csv = _write_blanked(tmp_path, "pv", "ac_power_kw")
    outdir = tmp_path / "rep_blank"
    rc = cli.main(["report", "--kind", "pv", "--csv", csv, "--out", str(outdir)])
    assert rc == 2
    assert not (outdir / "summary_pv.csv").exists()
    assert not (outdir / "report_pv.html").exists()


def test_partial_nan_still_ok(tmp_path, capsys):
    # 少量 NaN 仍应正常跑（不误杀 partial-year 缺测数据）
    from src import synth_data as SD
    df = SD.generate_wind_dataframe(n_hours=300)
    df.loc[df.index[:5], "power_kw"] = float("nan")
    p = tmp_path / "wind_partial_nan.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    rc = cli.main(["analyze", "--kind", "wind", "--csv", str(p)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["records"] == 300
