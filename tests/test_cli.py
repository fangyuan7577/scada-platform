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
