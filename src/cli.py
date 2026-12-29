"""命令行入口：无 GUI 环境下批量生成数据、跑分析、导出报告。

用法：
    python -m src.cli synth   --kind all --hours 8760 --out data
    python -m src.cli analyze --kind wind --csv data/sample_wind.csv --price 0.3949
    python -m src.cli report  --kind pv   --csv data/sample_pv.csv --out reports

设计：**只做参数解析与编排**，计算与导出复用 `src.pipeline` / `src.report`，
不复制任何业务口径，避免双份实现漂移。

输入校验：`analyze` / `report` 在 CSV 缺必需列（`io_utils.validate_schema`）时，
或必需列存在但**整列无有效数值**（全 NaN / 全脏值 / 全越限）时，`_read_input` 抛 `ValueError` →
`main` 捕获后输出 `{"status":"error",...}` 并 exit 2，**不产出任何结果 JSON 或报告文件**，
避免「缺列 / 无数据却成功退出、给出全 0 假结果」。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from . import config as C
from . import io_utils as IO
from . import pipeline as PL
from . import report as RP
from . import anomaly as AN
from . import synth_data as SD


def _read_input(path: str, kind: str) -> pd.DataFrame:
    bounds = IO.WIND_BOUNDS if kind == "wind" else IO.PV_BOUNDS
    raw = IO.read_csv_robust(path)
    # 缺必需列时直接失败，避免「清洗成缺列表后照常出全 0 结果」这种假成功
    missing = IO.validate_schema(raw, kind)
    if missing:
        raise ValueError(f"缺少必需列：{', '.join(missing)}")
    df, _ = IO.clean_frame(raw, bounds=bounds)
    # 列名存在但整列无有效数值（全 NaN / 全脏值 / 越限被置 NaN）时，下游会静默得到
    # 零损失 / 空曲线并给出「看似正常」的结果；这里显式失败，避免把「没数据」当「没问题」。
    empty = [c for c in IO.REQUIRED_COLS.get(kind, [])
             if c != "timestamp" and df[c].notna().sum() == 0]
    if empty:
        raise ValueError(f"必需列无有效数值（整列为空或全 NaN）：{', '.join(empty)}，无法分析")
    return df


def _wind_quality(res: dict) -> dict | None:
    s = res.get("eval", {}).get("summary", {})
    keys = ["Weibull_k", "Weibull_c", "分箱覆盖率", "低样本箱数", "空箱数"]
    return {k: s.get(k) for k in keys if k in s} or None


def cmd_synth(args) -> int:
    kinds = ["wind", "pv"] if args.kind == "all" else [args.kind]
    if "wind" in kinds:
        SD.generate_wind_dataframe(n_hours=args.hours).to_csv(
            Path(args.out) / "sample_wind.csv", index=False, encoding="utf-8")
    if "pv" in kinds:
        SD.generate_pv_dataframe(n_hours=args.hours).to_csv(
            Path(args.out) / "sample_pv.csv", index=False, encoding="utf-8")
    print(json.dumps({"status": "ok", "kind": args.kind, "hours": args.hours, "out": args.out},
                     ensure_ascii=False))
    return 0


def cmd_analyze(args) -> int:
    df = _read_input(args.csv, args.kind)
    res = (PL.run_wind_pipeline if args.kind == "wind" else PL.run_pv_pipeline)(df, price=args.price)
    b = res["metrics"]["binary"]
    mc = res["metrics"]["multiclass"]
    ev_ok = bool(res.get("eval_available"))
    out = {
        "kind": args.kind,
        "records": len(res["df"]),
        # 无 true_label 时离线评估不可得：输出 null，不伪装成 0.0
        "f1": round(b["f1"], 4) if ev_ok else None,
        "precision": round(b["precision"], 4) if ev_ok else None,
        "recall": round(b["recall"], 4) if ev_ok else None,
        "macro_f1": round(mc["macro_f1"], 4) if ev_ok else None,
        "eval_available": ev_ok,
        "loss_kwh": res["loss_summary"].get("总损失电量_kWh", 0.0),
        "loss_yuan": res["loss_summary"].get("总损失金额_元", 0.0),
        "unknown_loss_rows": res["loss_summary"].get("未知损失行数", 0),
        "degraded": res.get("degraded", []),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_report(args) -> int:
    df = _read_input(args.csv, args.kind)
    res = (PL.run_wind_pipeline if args.kind == "wind" else PL.run_pv_pipeline)(df, price=args.price)
    paths = RP.export_all(
        res["loss_df"], out_dir=args.out, kind=args.kind, price=args.price,
        inputs=RP.ReportInputs(
            kpis=res["kpis"], metrics=res["metrics"], loss_summary=res["loss_summary"],
            low_pr=res.get("low_pr_diag"), quality=_wind_quality(res),
            data_quality=res.get("quality"), recoverable=res.get("recoverable"),
            attribution_frame=AN.attribution_frame(res.get("attribution") or {}), kind=args.kind,
            degraded=res.get("degraded")))
    print(json.dumps({k: str(v) for k, v in paths.items()}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scada", description="新能源 SCADA 评估平台 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("synth", help="生成合成数据")
    ps.add_argument("--kind", choices=["wind", "pv", "all"], default="all")
    ps.add_argument("--hours", type=int, default=C.N_HOURS)
    ps.add_argument("--out", default=str(C.DATA_DIR))
    ps.set_defaults(func=cmd_synth)

    pa = sub.add_parser("analyze", help="跑分析并打印指标")
    pa.add_argument("--kind", choices=["wind", "pv"], required=True)
    pa.add_argument("--csv", required=True)
    pa.add_argument("--price", type=float, default=C.DEFAULT_PRICE)
    pa.set_defaults(func=cmd_analyze)

    pr = sub.add_parser("report", help="跑分析并导出报告")
    pr.add_argument("--kind", choices=["wind", "pv"], required=True)
    pr.add_argument("--csv", required=True)
    pr.add_argument("--out", default=str(C.ROOT_DIR / "reports"))
    pr.add_argument("--price", type=float, default=C.DEFAULT_PRICE)
    pr.set_defaults(func=cmd_report)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    Path(args.out).mkdir(parents=True, exist_ok=True) if hasattr(args, "out") else None
    try:
        return args.func(args)
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
