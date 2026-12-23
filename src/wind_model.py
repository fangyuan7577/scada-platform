"""风电性能评估：IEC 风格风速分箱与功率曲线拟合。

流程：
1. 过滤停机/限电记录；
2. 按风速箱统计均值/中位数/计数/标准差；
3. 生成理论功率曲线（分箱平滑 + 单调化）；
4. 计算残差、容量因子、等效满发小时、拟合优度 R²。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import metrics as M


def make_bins(step: float = C.WIND_BIN_STEP, max_speed: float = C.WIND_BIN_MAX) -> np.ndarray:
    """生成 0..max_speed 的等距分箱边界。"""
    return np.arange(0.0, max_speed + step, step)


def add_power_bin(df: pd.DataFrame, speed_col: str = "wind_speed",
                  step: float = C.WIND_BIN_STEP) -> pd.DataFrame:
    """为风速添加分箱标签（左闭右开，箱中心）。"""
    out = df.copy()
    edges = make_bins(step)
    out["bin_left"] = pd.cut(out[speed_col], bins=edges, right=False,
                             labels=edges[:-1]).astype(float)
    out["bin_center"] = out["bin_left"] + step / 2.0
    return out


def filter_operating(df: pd.DataFrame, power_col: str = "power_kw",
                     status_col: str = "status") -> pd.DataFrame:
    """过滤停机/限电/降容记录，仅保留正常运行样本用于拟合。"""
    out = df.copy()
    if status_col in out.columns:
        out = out[out[status_col] == C.STATUS_NORMAL]
    out = out[out[power_col].notna() & (out[power_col] > 0)]
    return out


def bin_power_curve(df: pd.DataFrame, speed_col: str = "wind_speed",
                    power_col: str = "power_kw", step: float = C.WIND_BIN_STEP) -> pd.DataFrame:
    """按风速箱统计功率均值/中位数/计数/标准差。"""
    work = add_power_bin(df, speed_col, step)
    work = work.dropna(subset=["bin_center"])
    g = work.groupby("bin_center")[power_col]
    table = pd.DataFrame({
        "bin_center": g.mean().index,
        "power_mean": g.mean().values,
        "power_median": g.median().values,
        "count": g.count().values,
        "power_std": g.std().values,
    })
    table = table.sort_values("bin_center").reset_index(drop=True)
    return table


def fit_theoretical_curve(table: pd.DataFrame, rated_kw: float = C.WIND_RATED_KW,
                          min_count: int = 1) -> pd.DataFrame:
    """基于分箱中位数生成理论功率曲线（单调非减 + 上界约束）。"""
    t = table.copy()
    t = t[t["count"] >= min_count]
    if t.empty:
        return pd.DataFrame(columns=["bin_center", "theoretical_kw"])
    theo = t["power_median"].fillna(t["power_mean"]).to_numpy(dtype=float)
    # 单调非减（累积最大），并做简单平滑
    theo = np.maximum.accumulate(theo)
    if len(theo) >= 3:
        kernel = np.array([0.25, 0.5, 0.25])
        padded = np.pad(theo, (1, 1), mode="edge")
        theo = np.convolve(padded, kernel, mode="valid")
        theo = np.maximum.accumulate(theo)
    theo = np.clip(theo, 0.0, rated_kw)
    return pd.DataFrame({"bin_center": t["bin_center"].to_numpy(), "theoretical_kw": theo})


def theoretical_power(speed, curve: pd.DataFrame) -> np.ndarray:
    """按理论曲线插值得到任意风速下的理论功率。"""
    speed = np.asarray(speed, dtype=float)
    if curve is None or curve.empty:
        return np.zeros_like(speed)
    xs = curve["bin_center"].to_numpy(dtype=float)
    ys = curve["theoretical_kw"].to_numpy(dtype=float)
    out = np.interp(speed, xs, ys, left=0.0, right=0.0)
    return out


def evaluate_wind(df: pd.DataFrame, power_col: str = "power_kw",
                  speed_col: str = "wind_speed", rated_kw: float = C.WIND_RATED_KW) -> dict:
    """完整风电评估，返回分箱表、理论曲线、残差与运行指标。"""
    if df is None or len(df) == 0:
        return {"bin_table": pd.DataFrame(), "curve": pd.DataFrame(),
                "residuals": np.array([]), "summary": {}}
    # 缺少必要列时返回安全空结果，避免上传残缺数据崩溃
    if speed_col not in df.columns or power_col not in df.columns:
        return {"bin_table": pd.DataFrame(), "curve": pd.DataFrame(),
                "residuals": np.array([]), "theoretical": np.zeros(len(df)),
                "summary": {}}

    op = filter_operating(df, power_col=power_col)
    table = bin_power_curve(op, speed_col=speed_col, power_col=power_col)
    curve = fit_theoretical_curve(table, rated_kw=rated_kw)

    theo_all = theoretical_power(df[speed_col].to_numpy(dtype=float), curve)
    resid = df[power_col].to_numpy(dtype=float) - theo_all

    # 仅在运行样本上计算拟合优度
    op_mask = df[power_col].notna() & (df[power_col] > 0)
    if "status" in df.columns:
        op_mask &= df["status"] == C.STATUS_NORMAL
    r2 = M.r2_score_np(df.loc[op_mask, power_col], theo_all[op_mask.to_numpy()]) if op_mask.any() else 0.0

    cf = M.capacity_factor(df[power_col], rated_kw)
    full_hours = M.equivalent_full_load_hours(df[power_col], rated_kw)

    summary = {
        "容量因子": round(cf, 4),
        "等效满发小时": round(full_hours, 1),
        "总发电量_kWh": round(M.energy_kwh(df[power_col]), 1),
        "功率曲线R2": round(r2, 4),
        "运行样本数": int(op_mask.sum()),
        "总分箱数": int(len(table)),
    }
    return {
        "bin_table": table,
        "curve": curve,
        "residuals": resid,
        "theoretical": theo_all,
        "summary": summary,
    }


def deviation_summary(residuals, rated_kw: float = C.WIND_RATED_KW) -> dict:
    """残差偏差摘要。"""
    r = np.asarray(residuals, dtype=float)
    r = r[~np.isnan(r)]
    if r.size == 0:
        return {}
    return {
        "residual_mean": float(np.mean(r)),
        "residual_std": float(np.std(r)),
        "residual_p05": float(np.percentile(r, 5)),
        "residual_p95": float(np.percentile(r, 95)),
        "underperform_ratio": float((r < -0.15 * rated_kw).mean()),
    }
