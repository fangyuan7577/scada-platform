"""损失电量与经济收益损失估算。

损失电量 = max(理论发电量 - 实际发电量, 0)，并按异常类型归因。
理论发电量口径：
- 风电：分箱理论功率曲线插值（正常运行样本拟合）；
- 光伏：参考发电量 × 设计 PR（取正常样本中位 PR）。
金额 = 损失电量 × 电价。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import wind_model as WM
from . import pv_model as PM


def _attribute(pred_labels: np.ndarray) -> np.ndarray:
    """将预测标签作为损失归因，normal 记为 normal。"""
    return pred_labels


def compute_wind_loss(df: pd.DataFrame, price: float = C.DEFAULT_PRICE,
                      label_col: str = "pred_label") -> pd.DataFrame:
    """计算风电逐点损失电量与金额。"""
    out = df.copy()
    ev = WM.evaluate_wind(out)
    curve = ev["curve"]
    theo = WM.theoretical_power(out["wind_speed"].to_numpy(dtype=float), curve)
    actual = out["power_kw"].to_numpy(dtype=float)
    theo = np.where(np.isfinite(theo), theo, 0.0)
    actual_filled = np.where(np.isfinite(actual), actual, 0.0)
    loss = np.clip(theo - actual_filled, 0.0, None)
    out["theoretical_kwh"] = np.round(theo, 3)
    out["loss_kwh"] = np.round(loss, 3)
    out["loss_yuan"] = np.round(loss * price, 2)
    if label_col in out.columns:
        out["loss_category"] = out[label_col]
    else:
        out["loss_category"] = "normal"
    return out


def compute_pv_loss(df: pd.DataFrame, price: float = C.DEFAULT_PRICE,
                    label_col: str = "pred_label") -> pd.DataFrame:
    """计算光伏逐点损失电量与金额。"""
    out = df.copy()
    work = PM.add_pr_columns(out)
    ref = work["ref_kwh"].to_numpy(dtype=float)
    actual = out["ac_power_kw"].to_numpy(dtype=float)

    # 设计 PR：正常白天样本中位 PR
    pr = work["pr"].to_numpy(dtype=float)
    status = out["inverter_status"].to_numpy() if "inverter_status" in out.columns else np.zeros(len(out))
    day = (ref > 1e-6) & np.isfinite(pr)
    normal_day = day & (status == C.STATUS_NORMAL)
    design_pr = float(np.nanmedian(pr[normal_day])) if normal_day.sum() > 5 else 0.8
    design_pr = max(design_pr, 0.5)

    theo = ref * design_pr
    theo = np.where(np.isfinite(theo), theo, 0.0)
    actual_filled = np.where(np.isfinite(actual), actual, 0.0)
    loss = np.clip(theo - actual_filled, 0.0, None)
    out["theoretical_kwh"] = np.round(theo, 3)
    out["loss_kwh"] = np.round(loss, 3)
    out["loss_yuan"] = np.round(loss * price, 2)
    out["loss_category"] = out[label_col] if label_col in out.columns else "normal"
    return out


def compute_loss(df: pd.DataFrame, kind: str, price: float = C.DEFAULT_PRICE,
                 label_col: str = "pred_label") -> pd.DataFrame:
    """按类型分发损失计算。"""
    if kind == "wind":
        return compute_wind_loss(df, price=price, label_col=label_col)
    if kind == "pv":
        return compute_pv_loss(df, price=price, label_col=label_col)
    raise ValueError(f"未知类型: {kind}")


def aggregate_by_category(df_loss: pd.DataFrame) -> pd.DataFrame:
    """按异常类型汇总损失电量与金额。"""
    if df_loss is None or df_loss.empty:
        return pd.DataFrame(columns=["loss_category", "loss_kwh", "loss_yuan", "count"])
    g = df_loss.groupby("loss_category")
    out = pd.DataFrame({
        "loss_kwh": g["loss_kwh"].sum(),
        "loss_yuan": g["loss_yuan"].sum(),
        "count": g.size(),
    }).reset_index()
    return out.sort_values("loss_kwh", ascending=False).reset_index(drop=True)


def aggregate_by_period(df_loss: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """按日/月汇总损失。freq: 'D' 或 'M'。"""
    if df_loss is None or df_loss.empty:
        return pd.DataFrame(columns=["period", "loss_kwh", "loss_yuan"])
    work = df_loss.copy()
    ts = pd.to_datetime(work["timestamp"], errors="coerce")
    # 丢弃无有效时间的记录，避免 NaT 造成聚合错位
    work = work.loc[ts.notna()].copy()
    ts = ts.loc[ts.notna()]
    if work.empty:
        return pd.DataFrame(columns=["period", "loss_kwh", "loss_yuan"])
    if freq == "M":
        work["period"] = ts.dt.to_period("M").astype(str)
    else:
        work["period"] = ts.dt.date.astype(str)
    g = work.groupby("period")
    out = pd.DataFrame({
        "loss_kwh": g["loss_kwh"].sum(),
        "loss_yuan": g["loss_yuan"].sum(),
    }).reset_index()
    return out


def loss_summary(df_loss: pd.DataFrame, kind: str) -> dict:
    """损失摘要 KPI。"""
    if df_loss is None or df_loss.empty:
        return {"总损失电量_kWh": 0.0, "总损失金额_元": 0.0, "损失率": 0.0}
    total_theo = float(df_loss["theoretical_kwh"].sum())
    total_loss = float(df_loss["loss_kwh"].sum())
    return {
        "总损失电量_kWh": round(total_loss, 1),
        "总损失金额_元": round(float(df_loss["loss_yuan"].sum()), 2),
        "理论发电量_kWh": round(total_theo, 1),
        "损失率": round(total_loss / total_theo, 4) if total_theo > 0 else 0.0,
        "类型": kind,
    }
