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


def _finalize(df: pd.DataFrame, theo, actual, price: float, label_col: str) -> pd.DataFrame:
    """写入理论电量、非负损失电量与金额，并按预测标签归因。

    v0.1.32：实测电量缺失（NaN）时损失**不可得** → `loss_kwh`/`loss_yuan` 记 NaN（不当作 0，
    否则 max(theo − 0, 0) 会把未知时段全部算成 100% 损失）。NaN 在汇总求和时自动被跳过。
    理论电量缺失（NaN）同样记 NaN 损失。示例：长缺口插值后剩余 NaN 的 10 h 不再虚增损失。
    """
    theo = np.asarray(theo, dtype=float)
    actual = np.asarray(actual, dtype=float)
    known = np.isfinite(theo) & np.isfinite(actual)
    theo0 = np.where(np.isfinite(theo), theo, 0.0)
    actual0 = np.where(np.isfinite(actual), actual, 0.0)
    loss = np.clip(theo0 - actual0, 0.0, None)
    loss[~known] = np.nan
    df["theoretical_kwh"] = np.round(theo0, 3)
    df["loss_kwh"] = np.round(loss, 3)
    df["loss_yuan"] = np.round(loss * price, 2)
    df["loss_category"] = df[label_col] if label_col in df.columns else "normal"
    return df


def _safe_col(df: pd.DataFrame, name: str) -> np.ndarray:
    """安全取数值列；缺失时返回全 0 数组，避免残缺上传数据崩溃。"""
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce").to_numpy(dtype=float)
    return np.zeros(len(df), dtype=float)


def compute_wind_loss(df: pd.DataFrame, price: float = C.DEFAULT_PRICE,
                      label_col: str = "pred_label", ev: dict | None = None) -> pd.DataFrame:
    """计算风电逐点损失电量与金额。缺必要列时损失按 0 处理。

    ev：可选，传入已算好的 `wind_model.evaluate_wind(df)`，避免重复拟合曲线。
    """
    out = df.copy()
    if "wind_speed" not in out.columns or "power_kw" not in out.columns:
        return _finalize(out, np.zeros(len(out)), np.zeros(len(out)), price, label_col)
    curve = (ev if ev is not None else WM.evaluate_wind(out))["curve"]
    theo = WM.theoretical_power(_safe_col(out, "wind_speed"), curve)
    return _finalize(out, theo, _safe_col(out, "power_kw"), price, label_col)


def compute_pv_loss(df: pd.DataFrame, price: float = C.DEFAULT_PRICE,
                    label_col: str = "pred_label") -> pd.DataFrame:
    """计算光伏逐点损失电量与金额。缺必要列时损失按 0 处理。

    缺 `inverter_status`（v0.1.35）：不能把缺失状态当「全部正常」来算 `design_pr`——
    改用**预测为 normal 的白天样本**的 PR 中位作降级基准（pred_label 由检测给出，非真值），
    并在返回 DataFrame 的 `attrs["degraded"]` 标记 `inverter_status`。
    """
    out = df.copy()
    if "poa" not in out.columns or "ac_power_kw" not in out.columns:
        return _finalize(out, np.zeros(len(out)), np.zeros(len(out)), price, label_col)
    work = PM.add_pr_columns(out)
    ref = work["ref_kwh"].to_numpy(dtype=float)
    actual = _safe_col(out, "ac_power_kw")

    # 设计 PR：正常白天样本中位 PR
    pr = work["pr"].to_numpy(dtype=float)
    day = (ref > 1e-6) & np.isfinite(pr)
    has_status = "inverter_status" in out.columns
    if has_status:
        status = out["inverter_status"].to_numpy()
        normal_day = day & (status == C.STATUS_NORMAL)
        degraded = []
    else:
        # 缺状态码：用预测标签 normal 作为运行正常的代理（不读 true_label）
        pred = (out[label_col].to_numpy() == "normal") if label_col in out.columns else np.ones(len(out), dtype=bool)
        normal_day = day & pred
        degraded = ["inverter_status"]
    design_pr = float(np.nanmedian(pr[normal_day])) if normal_day.sum() > 5 else 0.8
    design_pr = max(design_pr, 0.5)
    result = _finalize(out, ref * design_pr, actual, price, label_col)
    result.attrs["degraded"] = degraded
    return result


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


MONTHLY_REPORT_COLUMNS = [
    "period", "loss_kwh", "loss_yuan", "theoretical_kwh", "loss_rate", "top_category",
]


def monthly_loss_report(df_loss: pd.DataFrame) -> pd.DataFrame:
    """按月的损失报表：损失电量/金额/损失率/主因类型。

    口径：
    - 按月分组，损失电量 = Σloss_kwh，金额 = Σloss_yuan；
    - 月度损失率 = Σloss_kwh / Σtheoretical_kwh（与全局损失率同口径）；
    - 主因类型 = 该月损失电量最大的 loss_category（无损失则记 "none"）；
    - 无有效 timestamp 的行丢弃（复用 aggregate_by_period 的思路）。
    返回列固定为 MONTHLY_REPORT_COLUMNS，按月份升序。
    """
    if df_loss is None or df_loss.empty or "timestamp" not in df_loss.columns:
        return pd.DataFrame(columns=MONTHLY_REPORT_COLUMNS)
    work = df_loss.copy()
    ts = pd.to_datetime(work["timestamp"], errors="coerce")
    work = work.loc[ts.notna()].copy()
    if work.empty:
        return pd.DataFrame(columns=MONTHLY_REPORT_COLUMNS)
    work["period"] = ts.loc[ts.notna()].dt.to_period("M").astype(str)

    if "loss_category" not in work.columns:
        work["loss_category"] = "normal"
    if "theoretical_kwh" not in work.columns:
        work["theoretical_kwh"] = 0.0

    rows = []
    for period, g in work.groupby("period"):
        loss_kwh = float(g["loss_kwh"].sum())
        theo = float(g["theoretical_kwh"].sum())
        # 主因：该月按类别汇总损失电量取最大者
        if "loss_category" in g.columns and loss_kwh > 0:
            by_cat = g.groupby("loss_category")["loss_kwh"].sum()
            top = str(by_cat.idxmax()) if float(by_cat.max()) > 0 else "none"
        else:
            top = "none"
        rows.append({
            "period": period,
            "loss_kwh": round(loss_kwh, 1),
            "loss_yuan": round(float(g["loss_yuan"].sum()), 2),
            "theoretical_kwh": round(theo, 1),
            "loss_rate": round(loss_kwh / theo, 4) if theo > 0 else 0.0,
            "top_category": top,
        })
    out = pd.DataFrame(rows, columns=MONTHLY_REPORT_COLUMNS)
    return out.sort_values("period").reset_index(drop=True)


def loss_summary(df_loss: pd.DataFrame, kind: str) -> dict:
    """损失摘要 KPI。

    v0.1.32：`loss_kwh` 为 NaN 的行是「损失不可得」（实测缺失），求和自动跳过，
    并显式给出 `未知损失行数`；损失率分母只取**损失已知**的行对应的理论电量，避免分子分母错位。
    """
    if df_loss is None or df_loss.empty:
        return {"总损失电量_kWh": 0.0, "总损失金额_元": 0.0, "损失率": 0.0}
    total_theo = float(df_loss["theoretical_kwh"].sum())
    loss = df_loss["loss_kwh"]
    known = loss.notna()
    unknown = int((~known).sum())
    total_loss = float(loss[known].sum())
    theo_known = float(df_loss.loc[known, "theoretical_kwh"].sum())
    return {
        "总损失电量_kWh": round(total_loss, 1),
        "总损失金额_元": round(float(df_loss.loc[known, "loss_yuan"].sum()), 2),
        "理论发电量_kWh": round(total_theo, 1),
        "损失率": round(total_loss / theo_known, 4) if theo_known > 0 else 0.0,
        "未知损失行数": unknown,
        "类型": kind,
    }


def recoverable_loss(df_loss: pd.DataFrame) -> dict:
    """按可控性拆分损失：限电(外部) vs 欠性能/漂移(内部可修复)，口径见 docs/FORMULAS.md §4.2。

    - curtailment_kwh  ：限电损失（外部电网调度，场站不可控）
    - underperform_kwh ：欠性能损失（设备/运行可修复）
    - drift_kwh        ：传感器漂移导致的计量/控制偏差（可修复）
    - other_kwh        ：其余（未归因，含 shutdown 等）
    - recoverable_kwh / recoverable_yuan = underperform + drift（可修复部分）
    金额口径：各类按 loss_yuan 同源求和，与既有 loss_summary 一致。
    """
    keys = ["curtailment_kwh", "underperform_kwh", "drift_kwh", "other_kwh",
            "total_kwh"]
    if df_loss is None or df_loss.empty or "loss_category" not in df_loss.columns:
        return {k: 0.0 for k in keys + ["curtailment_yuan", "underperform_yuan",
                                        "drift_yuan", "other_yuan", "total_yuan",
                                        "recoverable_kwh", "recoverable_yuan"]}

    g = df_loss.groupby("loss_category")
    kwh = g["loss_kwh"].sum()
    yuan = g["loss_yuan"].sum()

    def _get(series, key):
        return float(series.get(key, 0.0))

    cur = _get(kwh, "curtailment")
    under = _get(kwh, "underperform")
    drift = _get(kwh, "sensor_drift")
    total = float(df_loss["loss_kwh"].sum())
    other = max(total - cur - under - drift, 0.0)

    cur_y = _get(yuan, "curtailment")
    under_y = _get(yuan, "underperform")
    drift_y = _get(yuan, "sensor_drift")
    total_y = float(df_loss["loss_yuan"].sum())
    other_y = max(total_y - cur_y - under_y - drift_y, 0.0)

    return {
        "curtailment_kwh": round(cur, 1),
        "underperform_kwh": round(under, 1),
        "drift_kwh": round(drift, 1),
        "other_kwh": round(other, 1),
        "total_kwh": round(total, 1),
        "curtailment_yuan": round(cur_y, 2),
        "underperform_yuan": round(under_y, 2),
        "drift_yuan": round(drift_y, 2),
        "other_yuan": round(other_y, 2),
        "total_yuan": round(total_y, 2),
        "recoverable_kwh": round(under + drift, 1),
        "recoverable_yuan": round(under_y + drift_y, 2),
    }
