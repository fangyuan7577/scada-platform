"""光伏性能评估：PR、理论 vs 实际、逆变器效率。

核心假设（详见 docs/FORMULAS.md）：
- 参考发电量(kWh) = POA 辐照量(kWh/m²) × 装机容量(kWp) × PR_ref
  本平台采用 IEC 61724 的 PR 定义：PR = 实际发电量 / (POA辐照量 × 装机容量)，
  即 PR_ref 取 1，直接反映系统综合效率。
- 逐小时 POA(W/m²) 数值即该小时辐照量 Wh/m²，除以 1000 得 kWh/m²。
- 逆变器效率 = 交流发电量 / 直流发电量。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C


def reference_energy_kwh(poa_wm2) -> np.ndarray:
    """参考发电量 = POA(kWh/m²) × 装机容量(kWp)。逐小时 W/m²→kWh/m²。"""
    poa = np.asarray(poa_wm2, dtype=float)
    return (poa / 1000.0) * C.PV_CAPACITY_KWP


def performance_ratio(ac_power_kw, poa_wm2) -> np.ndarray:
    """逐点 PR = 实际 kWh / 参考 kWh；参考为 0 处返回 NaN。"""
    ac = np.asarray(ac_power_kw, dtype=float)
    ref = reference_energy_kwh(poa_wm2)
    with np.errstate(divide="ignore", invalid="ignore"):
        pr = np.where(ref > 1e-9, ac / ref, np.nan)
    return pr


def inverter_efficiency(dc_power_kw, ac_power_kw) -> np.ndarray:
    """逆变器效率 = AC / DC；DC 为 0 处 NaN。"""
    dc = np.asarray(dc_power_kw, dtype=float)
    ac = np.asarray(ac_power_kw, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        eff = np.where(dc > 1e-9, ac / dc, np.nan)
    return eff


def add_pr_columns(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw",
                   dc_col: str = "dc_power_kw") -> pd.DataFrame:
    """为光伏数据添加参考发电量、PR、逆变器效率列。"""
    out = df.copy()
    out["ref_kwh"] = reference_energy_kwh(out[poa_col])
    out["pr"] = performance_ratio(out[ac_col], out[poa_col])
    if dc_col in out.columns:
        out["inv_eff"] = inverter_efficiency(out[dc_col], out[ac_col])
    return out


def daily_pr(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw") -> pd.DataFrame:
    """按日聚合 PR = ΣAC / Σ参考发电量。"""
    work = df.copy()
    work["date"] = pd.to_datetime(work["timestamp"]).dt.date
    g = work.groupby("date")
    ref = g.apply(lambda x: reference_energy_kwh(x[poa_col]).sum(), include_groups=False)
    ac = g[ac_col].sum()
    out = pd.DataFrame({"ref_kwh": ref, "ac_kwh": ac})
    out["pr"] = np.where(out["ref_kwh"] > 1e-9, out["ac_kwh"] / out["ref_kwh"], np.nan)
    return out.reset_index()


def monthly_pr(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw") -> pd.DataFrame:
    """按月聚合 PR。"""
    work = df.copy()
    work["month"] = pd.to_datetime(work["timestamp"]).dt.to_period("M").astype(str)
    g = work.groupby("month")
    ref = g.apply(lambda x: reference_energy_kwh(x[poa_col]).sum(), include_groups=False)
    ac = g[ac_col].sum()
    out = pd.DataFrame({"ref_kwh": ref, "ac_kwh": ac})
    out["pr"] = np.where(out["ref_kwh"] > 1e-9, out["ac_kwh"] / out["ref_kwh"], np.nan)
    return out.reset_index()


def evaluate_pv(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw",
                dc_col: str = "dc_power_kw") -> dict:
    """完整光伏评估。"""
    if df is None or len(df) == 0:
        return {"daily_pr": pd.DataFrame(), "monthly_pr": pd.DataFrame(),
                "pr_series": np.array([]), "summary": {}}
    # 缺少必要列时返回安全空结果，避免上传残缺数据崩溃
    if poa_col not in df.columns or ac_col not in df.columns:
        return {"daily_pr": pd.DataFrame(), "monthly_pr": pd.DataFrame(),
                "pr_series": np.array([]), "summary": {}, "work": df.copy()}

    work = add_pr_columns(df, poa_col=poa_col, ac_col=ac_col, dc_col=dc_col)
    day = daily_pr(work, poa_col=poa_col, ac_col=ac_col)
    mon = monthly_pr(work, poa_col=poa_col, ac_col=ac_col)

    # 有效 PR：仅白天有辐照
    pr_valid = work["pr"][work["ref_kwh"] > 1e-9].dropna()
    daytime = work[work["ref_kwh"] > 1e-9]

    # 逆变器效率：仅统计白天且有效值，避免全 NaN 或空集导致 nan
    if "inv_eff" in daytime.columns and daytime["inv_eff"].notna().any():
        inv_eff_mean = round(float(daytime["inv_eff"].mean()), 4)
    else:
        inv_eff_mean = 0.0

    summary = {
        "系统PR": round(float(day["ac_kwh"].sum() / day["ref_kwh"].sum()), 4) if day["ref_kwh"].sum() > 0 else 0.0,
        "PR中位数": round(float(pr_valid.median()), 4) if not pr_valid.empty else 0.0,
        "PR均值": round(float(pr_valid.mean()), 4) if not pr_valid.empty else 0.0,
        "PR标准差": round(float(pr_valid.std()), 4) if not pr_valid.empty else 0.0,
        "逆变器效率均值": inv_eff_mean,
        "总发电量_kWh": round(float(work[ac_col].sum()), 1),
        "参考发电量_kWh": round(float(work["ref_kwh"].sum()), 1),
        "白天样本数": int(len(daytime)),
    }
    return {
        "daily_pr": day,
        "monthly_pr": mon,
        "pr_series": pr_valid.to_numpy(),
        "summary": summary,
        "work": work,
    }


def low_pr_periods(daily: pd.DataFrame, threshold: float = 0.7) -> pd.DataFrame:
    """识别低 PR 时段（日 PR 低于阈值）。"""
    if daily is None or daily.empty:
        return pd.DataFrame()
    return daily[daily["pr"] < threshold].reset_index(drop=True)


LOW_PR_COLUMNS = ["date", "pr", "poa_mean", "inv_eff_median", "cause"]


def low_pr_diagnosis(df: pd.DataFrame, threshold: float = 0.7,
                     low_poa: float = 300.0, low_inv_eff: float = 0.85,
                     poa_col: str = "poa", ac_col: str = "ac_power_kw",
                     dc_col: str = "dc_power_kw") -> pd.DataFrame:
    """低 PR 日诊断与归因（口径见 docs/FORMULAS.md §2.5）。

    对每个日 PR < threshold 的日子，计算当日白天平均 POA 与逆变器效率中位，并按
    优先级归因：
    1) 逆变器效率中位 < low_inv_eff（0.85）→ "逆变器效率低"（设备/逆变侧问题）
    2) 白天平均 POA < low_poa（300 W/m²）→ "低辐照天气"（外部资源，非缺陷）
    3) 其余 → "疑似欠性能"（辐照正常但 PR 偏低，需重点排查）
    仅诊断、不改变既有 PR 计算与 anomaly 判定。
    """
    if df is None or len(df) == 0 or poa_col not in df.columns or ac_col not in df.columns:
        return pd.DataFrame(columns=LOW_PR_COLUMNS)
    work = add_pr_columns(df, poa_col=poa_col, ac_col=ac_col, dc_col=dc_col)
    if "timestamp" not in work.columns:
        return pd.DataFrame(columns=LOW_PR_COLUMNS)
    work["date"] = pd.to_datetime(work["timestamp"], errors="coerce").dt.date
    work = work[work["date"].notna()]
    day_mask = work["ref_kwh"] > 1e-9
    work = work[day_mask]
    if work.empty:
        return pd.DataFrame(columns=LOW_PR_COLUMNS)

    rows = []
    for date, g in work.groupby("date"):
        ref_sum = float(g["ref_kwh"].sum())
        if ref_sum <= 1e-9:
            continue
        pr = float(g[ac_col].sum() / ref_sum)
        if pr >= threshold:
            continue
        poa_mean = float(np.nanmean(pd.to_numeric(g[poa_col], errors="coerce")))
        inv = g["inv_eff"].dropna() if "inv_eff" in g.columns else pd.Series(dtype=float)
        inv_med = float(inv.median()) if not inv.empty else float("nan")
        if np.isfinite(inv_med) and inv_med < low_inv_eff:
            cause = "逆变器效率低"
        elif np.isfinite(poa_mean) and poa_mean < low_poa:
            cause = "低辐照天气"
        else:
            cause = "疑似欠性能"
        rows.append({"date": str(date), "pr": round(pr, 4),
                     "poa_mean": round(poa_mean, 1) if np.isfinite(poa_mean) else None,
                     "inv_eff_median": round(inv_med, 4) if np.isfinite(inv_med) else None,
                     "cause": cause})
    return pd.DataFrame(rows, columns=LOW_PR_COLUMNS).sort_values("pr").reset_index(drop=True)
