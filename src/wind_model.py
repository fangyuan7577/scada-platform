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
    # 分箱质量诊断（新增键，向后兼容）
    bq = bin_quality(table)
    summary["分箱覆盖率"] = bq["coverage"]
    summary["低样本箱数"] = bq["low_count_bins"]
    summary["空箱数"] = bq["empty_bins"]
    return {
        "bin_table": table,
        "curve": curve,
        "residuals": resid,
        "theoretical": theo_all,
        "summary": summary,
    }


def bin_quality(bin_table: pd.DataFrame, min_count: int = C.WIND_BIN_MIN_COUNT,
                v_in: float = C.WIND_CUT_IN, v_out: float = C.WIND_CUT_OUT) -> dict:
    """分箱质量诊断（口径见 docs/FORMULAS.md §1.5）。

    定义（分母取**功率曲线有效区间** [v_in, v_out]，因为切入以下/切出以上天然无
    正常发电样本，纳入分母会把物理必然的空白误判为数据缺陷）：
    - n_bins        ：bin_table 中出现（有样本）的分箱数。
    - empty_bins    ：[v_in, v_out] 内应有箱数 − 有样本箱数（有效区间内的空洞）。
    - low_count_bins：0 < count < min_count 的箱数（样本不足，均值不可靠，多见于高风速尾部）。
    - coverage      ：有效区间内有样本箱数 / 应有箱数，∈[0,1]，反映功率曲线由样本支撑的覆盖程度。
    """
    step = float(np.median(np.diff(sorted(bin_table["bin_center"].unique())))) \
        if bin_table is not None and len(bin_table) >= 2 else C.WIND_BIN_STEP
    n_expected = int(round((v_out - v_in) / step)) if step > 0 else 0
    if bin_table is None or len(bin_table) == 0 or "count" not in bin_table.columns:
        return {"n_bins": 0, "empty_bins": n_expected, "low_count_bins": 0, "coverage": 0.0}

    counts = pd.to_numeric(bin_table["count"], errors="coerce").fillna(0)
    centers = pd.to_numeric(bin_table["bin_center"], errors="coerce")
    in_range = (centers >= v_in) & (centers < v_out)
    with_data = int(((counts > 0) & in_range).sum())
    low = int(((counts > 0) & (counts < min_count)).sum())
    empty = max(n_expected - with_data, 0)
    coverage = min(with_data / n_expected, 1.0) if n_expected > 0 else 0.0
    return {
        "n_bins": int((counts > 0).sum()),
        "empty_bins": empty,
        "low_count_bins": low,
        "coverage": round(float(coverage), 4),
    }


def deviation_summary(residuals, rated_kw: float = C.WIND_RATED_KW) -> dict:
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
