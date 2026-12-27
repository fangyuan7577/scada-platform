"""端到端分析流程编排。

将清洗 → 评估 → 异常诊断 → 损失经济 → 指标汇总串成一条可复用管线，
供 Streamlit 看板与 pytest 复用，避免逻辑散落。
"""
from __future__ import annotations

import pandas as pd

from . import config as C
from . import io_utils as IO
from . import wind_model as WM
from . import pv_model as PM
from . import anomaly as AN
from . import loss_econ as LE
from . import metrics as M


def _assemble(kind: str, det, quality, ev, metrics, loss_df,
              cat: str) -> dict:
    """汇总各模块结果为统一字典（风电/光伏共用）。"""
    loss_sum = LE.loss_summary(loss_df, cat)
    kpis = dict(ev["summary"])
    # 缺失可选诊断列时，anomaly 会在 attrs["degraded"] 记下被跳过的判据依赖列（不静默）；
    # 评估层（如 pv_model.evaluate_pv 缺 dc_power_kw）也会带 degraded，一并汇总去重。
    degraded = list(det.attrs.get("degraded", []))
    for col in ev.get("degraded", []) or []:
        if col not in degraded:
            degraded.append(col)
    # 缺 true_label（真实上传数据通常没有）时离线评估指标不可得：
    # 不能把「没算」写成 0.0（看起来像 F1=0 的差模型），应留 None 并显式标注不可得。
    eval_available = bool(metrics.get("binary"))
    kpis.update({
        "记录数": len(det),
        "异常记录数": int((det["pred_label"] != "normal").sum()),
        "二分类F1": round(metrics["binary"].get("f1", 0.0), 4) if eval_available else None,
        "多分类MacroF1": round(metrics["multiclass"].get("macro_f1", 0.0), 4) if eval_available else None,
        "离线评估": "可用" if eval_available else "不可得（缺 true_label）",
        "诊断降级字段": "、".join(degraded) if degraded else "无",
    })
    return {
        "kind": kind, "df": det, "quality": quality, "eval": ev,
        "degraded": degraded,
        "eval_available": eval_available,
        "metrics": metrics, "loss_df": loss_df, "loss_summary": loss_sum,
        "unknown_loss_rows": int(loss_sum.get("未知损失行数", 0)),
        "loss_by_cat": LE.aggregate_by_category(loss_df),
        "loss_by_day": LE.aggregate_by_period(loss_df, "D"),
        "loss_by_month": LE.aggregate_by_period(loss_df, "M"),
        "monthly_report": LE.monthly_loss_report(loss_df),
        "recoverable": LE.recoverable_loss(loss_df),
        "attribution": AN.attribution_summary(det),
        "kpis": kpis,
    }


def run_wind_pipeline(df_raw: pd.DataFrame, price: float = C.DEFAULT_PRICE) -> dict:
    """风电全流程分析。"""
    df, quality = IO.clean_frame(df_raw, bounds=IO.WIND_BOUNDS)
    df = IO.fill_missing(df, ["wind_speed", "power_kw", "rotor_rpm", "pitch_deg"], method="interpolate")
    ev = WM.evaluate_wind(df)
    det = AN.detect_wind(df, ev=ev)                       # 复用 ev，避免重复拟合曲线
    metrics = M.evaluate_detection(det, "true_label", "pred_label", labels=C.LABELS)
    loss_df = LE.compute_wind_loss(det, price=price, ev=ev)  # 复用 ev
    return _assemble("wind", det, quality, ev, metrics, loss_df, "wind")


def run_pv_pipeline(df_raw: pd.DataFrame, price: float = C.DEFAULT_PRICE) -> dict:
    """光伏全流程分析。"""
    df, quality = IO.clean_frame(df_raw, bounds=IO.PV_BOUNDS)
    df = IO.fill_missing(df, ["ghi", "poa", "module_temp", "dc_power_kw", "ac_power_kw"],
                         method="interpolate")
    ev = PM.evaluate_pv(df)
    det = AN.detect_pv(df)
    metrics = M.evaluate_detection(det, "true_label", "pred_label", labels=C.LABELS)
    loss_df = LE.compute_pv_loss(det, price=price)
    res = _assemble("pv", det, quality, ev, metrics, loss_df, "pv")
    # 损失计算层（缺 inverter_status 时 design_pr 走降级基准）也会带 degraded，并入统一列表去重
    for col in loss_df.attrs.get("degraded", []) or []:
        if col not in res["degraded"]:
            res["degraded"].append(col)
            res["kpis"]["诊断降级字段"] = "、".join(res["degraded"])
    res["low_pr_diag"] = PM.low_pr_diagnosis(df)
    res["pr_sensitivity"] = PM.pr_temp_sensitivity(df)
    return res
