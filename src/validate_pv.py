"""光伏 PR 对标验证：本平台口径 vs 独立解析口径。

目的：回答"我们的 PR 计算有多少偏差"。两条口径相互独立：
- 本平台口径（ours）：`PR = AC电量 / (POA辐照量 × 装机容量)`，直接量测比。
- 解析口径（ref）：由物理参数推导的**期望** PR，不读取 AC 实测功率：
    DC_theory = 容量 × (POA/1000) × 温度修正
    AC_theory = DC_theory × 逆变器效率 × (1 − 系统损失)
    PR_ref    = AC_theory / (POA/1000 × 容量)
              = 温度修正 × 逆变器效率 × (1 − 系统损失)
即解析 PR 只看辐照与温度，代表"理论上该系统此刻应有的 PR"；
与实测 PR 之差反映真实运行相对理论期望的偏离（含故障、噪声、模型误差）。

假设（与 config 一致，见 docs/FORMULAS.md）：
- 温度修正 `1 + γ·(T_mod − 25)`，γ = PV_TEMP_COEFF = −0.004 /℃；
- 逆变器效率取额定 PV_INVERTER_EFF；系统损失取 PV_SYSTEM_LOSS；
- 夜间（POA ≤ 门槛）PR 无意义，置 NaN，不参与偏差统计。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

DEVIATION_COLUMNS = ["timestamp", "poa", "ac_power_kw", "pr_ours", "pr_ref", "abs_diff"]
DAY_POA_MIN = 100.0   # 白天辐照门槛 W/m²（低于此 PR 无意义）


def _safe_num(df: pd.DataFrame, name: str) -> np.ndarray:
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce").to_numpy(dtype=float)
    return np.full(len(df), np.nan, dtype=float)


def analytical_pr(df: pd.DataFrame, poa_col: str = "poa",
                  temp_col: str = "module_temp") -> np.ndarray:
    """解析口径的期望 PR（独立实现，不使用 AC 实测功率）。

    返回逐时段 PR_ref；夜间或 POA 缺失处为 NaN。
    """
    poa = _safe_num(df, poa_col)
    if temp_col in df.columns:
        tmod = _safe_num(df, temp_col)
        derate = 1.0 + C.PV_TEMP_COEFF * (tmod - C.PV_STC_TEMP)
        derate = np.clip(derate, 0.5, 1.1)
    else:
        derate = np.ones(len(df), dtype=float)   # 无组件温度则不修正

    pr_ref = derate * C.PV_INVERTER_EFF * (1.0 - C.PV_SYSTEM_LOSS)
    # 白天才有意义；POA 非正或缺失置 NaN
    with np.errstate(invalid="ignore"):
        pr_ref = np.where(np.isfinite(poa) & (poa > 1e-9), pr_ref, np.nan)
    return pr_ref


def _ours_pr(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw") -> np.ndarray:
    """本平台口径 PR（独立于解析口径）：AC / (POA/1000 × 容量)。"""
    from .pv_model import performance_ratio
    return performance_ratio(_safe_num(df, ac_col), _safe_num(df, poa_col))


def compare_pr(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw",
               temp_col: str = "module_temp", status_col: str = "inverter_status",
               day_poa_min: float = DAY_POA_MIN) -> pd.DataFrame:
    """逐时段对比两套 PR 口径，返回含 pr_ours / pr_ref / abs_diff 的表（瞬时口径，噪声大）。"""
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=DEVIATION_COLUMNS)
    if poa_col not in df.columns or ac_col not in df.columns:
        return pd.DataFrame(columns=DEVIATION_COLUMNS)

    out = pd.DataFrame({
        "timestamp": df["timestamp"] if "timestamp" in df.columns else pd.Series(range(len(df))),
        "poa": _safe_num(df, poa_col),
        "ac_power_kw": _safe_num(df, ac_col),
        "pr_ours": _ours_pr(df, poa_col, ac_col),
        "pr_ref": analytical_pr(df, poa_col, temp_col),
    })
    out["abs_diff"] = np.abs(out["pr_ours"] - out["pr_ref"])
    # 标记白天且两套口径均有效
    out["daytime"] = out["poa"] > day_poa_min
    if status_col in df.columns:
        out["status"] = df[status_col].to_numpy()
    return out[DEVIATION_COLUMNS + [c for c in ("daytime", "status") if c in out.columns]]


DAILY_DEVIATION_COLUMNS = ["date", "ref_kwh", "ac_kwh", "pr_ours", "pr_ref", "abs_diff"]


def daily_compare_pr(df: pd.DataFrame, poa_col: str = "poa", ac_col: str = "ac_power_kw",
                     temp_col: str = "module_temp", status_col: str = "inverter_status",
                     day_poa_min: float = DAY_POA_MIN) -> pd.DataFrame:
    """按日聚合的 PR 对标（IEC 61724 口径：PR 按能量聚合，非瞬时）。

    - pr_ours = ΣAC / Σ参考发电量（当日）；
    - pr_ref  = 当日白天（POA>门槛）解析 PR 按 POA 的加权平均（代表理论期望）；
    - 仅统计状态正常样本（排除已知故障），避免口径混合。
    这是 PR 偏差的**主验收口径**（瞬时口径受噪声放大，仅作明细参考）。
    """
    if df is None or len(df) == 0 or poa_col not in df.columns or ac_col not in df.columns:
        return pd.DataFrame(columns=DAILY_DEVIATION_COLUMNS)
    work = df.copy()
    if "timestamp" not in work.columns:
        return pd.DataFrame(columns=DAILY_DEVIATION_COLUMNS)
    work["date"] = pd.to_datetime(work["timestamp"], errors="coerce").dt.date
    work = work[work["date"].notna()]
    if status_col in work.columns:
        work = work[work[status_col] == C.STATUS_NORMAL]
    work["_ref"] = pd.Series(reference_energy_kwh_series(work[poa_col]), index=work.index)
    work["_pr_ref"] = analytical_pr(work, poa_col, temp_col)
    work["_poa"] = _safe_num(work, poa_col)

    rows = []
    for date, g in work.groupby("date"):
        ref_sum = float(g["_ref"].sum())
        ac_sum = float(_safe_num(g, ac_col).sum())
        day = g[g["_poa"] > day_poa_min]
        if ref_sum <= 1e-9 or day.empty or day["_pr_ref"].notna().sum() == 0:
            continue
        pr_ours = ac_sum / ref_sum
        pr_ref = float(np.average(day["_pr_ref"].dropna(),
                                  weights=day.loc[day["_pr_ref"].notna(), "_poa"]))
        rows.append({"date": str(date), "ref_kwh": round(ref_sum, 1), "ac_kwh": round(ac_sum, 1),
                     "pr_ours": round(pr_ours, 4), "pr_ref": round(pr_ref, 4),
                     "abs_diff": round(abs(pr_ours - pr_ref), 4)})
    return pd.DataFrame(rows, columns=DAILY_DEVIATION_COLUMNS).sort_values("date").reset_index(drop=True)


def reference_energy_kwh_series(poa) -> np.ndarray:
    """与 pv_model.reference_energy_kwh 同式，但独立实现以便对标（避免与主实现耦合）。"""
    poa = np.asarray(poa, dtype=float)
    return (poa / 1000.0) * C.PV_CAPACITY_KWP


def deviation_summary(cmp_df: pd.DataFrame) -> dict:
    """偏差汇总：统计存在 abs_diff 的有效样本。

    返回 mean_abs_diff / p95_abs_diff / max_abs_diff / n_samples。
    传入日聚合表（daily_compare_pr）即得 PR 偏差主口径；传入瞬时表则含白天正常样本。
    """
    if cmp_df is None or cmp_df.empty or "abs_diff" not in cmp_df.columns:
        return {"mean_abs_diff": 0.0, "p95_abs_diff": 0.0, "max_abs_diff": 0.0, "n_samples": 0}
    m = cmp_df["abs_diff"].notna()
    if "daytime" in cmp_df.columns:
        m = m & cmp_df["daytime"]
    d = cmp_df.loc[m, "abs_diff"].dropna()
    if d.empty:
        return {"mean_abs_diff": 0.0, "p95_abs_diff": 0.0, "max_abs_diff": 0.0, "n_samples": 0}
    return {
        "mean_abs_diff": round(float(d.mean()), 4),
        "p95_abs_diff": round(float(np.percentile(d, 95)), 4),
        "max_abs_diff": round(float(d.max()), 4),
        "n_samples": int(d.size),
    }


def export_deviation_csv(cmp_df: pd.DataFrame, path) -> "object":
    """导出逐时段偏差表为 CSV。"""
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    cmp_df.to_csv(p, index=False, encoding="utf-8-sig")
    return p
