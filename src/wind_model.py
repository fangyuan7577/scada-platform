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
from scipy import stats
from scipy.integrate import quad

from . import config as C
from . import metrics as M


def make_bins(step: float = C.WIND_BIN_STEP, max_speed: float = C.WIND_BIN_MAX) -> np.ndarray:
    """生成 0..max_speed 的等距分箱边界。"""
    return np.arange(0.0, max_speed + step, step)


# ----------------------------------------------------------------------
# Weibull 风速分布拟合与风资源评估（口径见 docs/FORMULAS.md §1.6）
# ----------------------------------------------------------------------
def fit_weibull(speed) -> dict:
    """对风速样本拟合 Weibull 分布（两参数），返回 {k, c, mean, n}。

    - 使用 scipy 的 MLE（location 固定为 0）；失败时回退到矩估计。
    - 样本口径：应传入**原始风速序列**（不做功率/状态筛选），仅剔除 NaN 与负值。
    """
    v = np.asarray(speed, dtype=float)
    v = v[np.isfinite(v) & (v >= 0)]
    n = int(v.size)
    if n < 3 or np.allclose(v, v[0]):
        return {"k": float("nan"), "c": float("nan"), "mean": float(v.mean()) if n else 0.0, "n": n}
    try:
        k, _, c = stats.weibull_min.fit(v, floc=0.0)
    except Exception:
        # 矩估计回退：c ≈ mean/Γ(1+1/k)，k 由变异系数近似
        mean = float(v.mean())
        std = float(v.std())
        cv = std / mean if mean > 0 else 1.0
        k = max((cv) ** (-1.086), 0.5)
        c = mean / max(stats.gamma(1.0 + 1.0 / k), 1e-6)
    return {"k": round(float(k), 4), "c": round(float(c), 4),
            "mean": round(float(v.mean()), 4), "n": n}


def wind_power_density(speed, air_density: float = C.AIR_DENSITY_DEFAULT) -> float:
    """风功率密度 (W/m²) = ½·ρ·E[v³]（对给定风速样本直接求三阶矩）。"""
    v = np.asarray(speed, dtype=float)
    v = v[np.isfinite(v)]
    if v.size == 0:
        return 0.0
    return float(0.5 * air_density * np.mean(v ** 3))


def _power_curve_kw(v, rated_kw: float = C.WIND_RATED_KW) -> np.ndarray:
    """简化功率曲线（与 synth_data.wind_power_curve 同构），向量化以便积分。"""
    v = np.asarray(v, dtype=float)
    out = np.zeros_like(v)
    ramp = (v >= C.WIND_CUT_IN) & (v < C.WIND_RATED_SPEED)
    x = (v[ramp] - C.WIND_CUT_IN) / (C.WIND_RATED_SPEED - C.WIND_CUT_IN)
    out[ramp] = rated_kw * (x ** 3)
    out[(v >= C.WIND_RATED_SPEED) & (v < C.WIND_CUT_OUT)] = rated_kw
    return out


def weibull_theoretical_energy(k: float, c: float, rated_kw: float = C.WIND_RATED_KW,
                               hours: float = 8760.0) -> float:
    """按 Weibull 分布积分功率曲线得到的年理论发电量 (kWh)。

    E = hours · ∫ P(v) · f_weibull(v) dv，积分区间 [v_in, v_out]。
    """
    return _weibull_energy_impl(k, c, rated_kw, hours)


def capacity_factor_gap(speed, actual_power_kw, rated_kw: float = C.WIND_RATED_KW,
                        hours: float | None = None) -> dict:
    """Weibull 理论容量因子 vs 实际容量因子对标（口径见 docs/FORMULAS.md §1.7）。

    - cf_theoretical：由风速 Weibull 分布积分功率曲线得理论年发电量 / (额定×时长)，
      代表"若机组按理论曲线满性能运行、无停机/限电/欠性能"的容量因子。
    - cf_actual：实测功率容量因子。
    - gap = cf_theoretical − cf_actual；gap_ratio = gap / cf_theoretical。
    理论≥实际为正常（实际含各类损失）；若实际 > 理论，说明功率曲线或数据存在异常（负 gap）。

    hours：数据覆盖的小时数；**默认 None = 用实际有效功率点数**（上传数据通常不足 8760 行）。
    修复前默认写死 8760，partial-year 数据上 cf_actual 被压到 1/29（300 h: 0.0116 而非 0.3392），
    gap 虚高到 0.3626，与同页 summary["容量因子"] 自相矛盾。cf_theoretical 对 hours 不敏感
    （e_theo 与 hours 成正比、归一化后抵消），仍按 8760 h 年化。
    """
    v = np.asarray(speed, dtype=float)
    p = np.asarray(actual_power_kw, dtype=float)
    wf = fit_weibull(v)
    hours_theory = float(hours) if hours is not None else 8760.0
    e_theo = weibull_theoretical_energy(wf["k"], wf["c"], rated_kw=rated_kw, hours=hours_theory)
    cf_theo = e_theo / (rated_kw * hours_theory) if rated_kw > 0 and hours_theory > 0 else 0.0
    cf_act = M.capacity_factor(p, rated_kw, n_hours=hours)
    gap = cf_theo - cf_act
    return {
        "cf_theoretical": round(float(cf_theo), 4),
        "cf_actual": round(float(cf_act), 4),
        "gap": round(float(gap), 4),
        "gap_ratio": round(float(gap / cf_theo), 4) if cf_theo > 0 else 0.0,
    }


def _weibull_energy_impl(k, c, rated_kw, hours) -> float:
    """weibull_theoretical_energy 的实现（供内部复用）。"""
    if not np.isfinite(k) or not np.isfinite(c) or c <= 0 or k <= 0:
        return 0.0

    def integrand(v):
        return float(_power_curve_kw(np.array([v]), rated_kw)[0]) * stats.weibull_min.pdf(v, k, loc=0, scale=c)

    val, _ = quad(integrand, C.WIND_CUT_IN, C.WIND_CUT_OUT, limit=200)
    return float(max(val, 0.0) * hours)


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


def fit_robust_curve(df: pd.DataFrame, speed_col: str = "wind_speed",
                     power_col: str = "power_kw", rated_kw: float = C.WIND_RATED_KW,
                     max_iter: int = 3, k: float = C.DRIFT_UNDERPERF_RATIO) -> dict:
    """缺 `status` 列时的稳健功率曲线拟合（v0.1.34，见 docs/FORMULAS.md §1.10）。

    没有状态码时无法用 `filter_operating` 排除限电/欠性能/停机样本，只能先用全部有功率
    样本拟合，再按「残差显著为负」（resid < −k·P_rated，k 与欠性能判据同源）迭代筛掉异常点。
    返回 {table, curve, keep_mask}；keep_mask 是传入 df 行索引上的布尔数组（拟合内点）。
    """
    idx = df.index
    has_power = df[power_col].notna() & (df[power_col] > 0) & df[speed_col].notna()
    candidates = has_power.copy()
    table = bin_power_curve(df.loc[candidates], speed_col=speed_col, power_col=power_col)
    curve = fit_theoretical_curve(table, rated_kw=rated_kw)
    for _ in range(max(0, max_iter)):
        if candidates.sum() == 0:
            break
        theo = theoretical_power(df.loc[candidates, speed_col].to_numpy(dtype=float), curve)
        resid = df.loc[candidates, power_col].to_numpy(dtype=float) - theo
        keep = resid >= -k * rated_kw
        new_candidates = pd.Series(False, index=idx)
        new_candidates.loc[df.loc[candidates].index[keep]] = True
        if new_candidates.equals(candidates):
            break
        try_curve = fit_theoretical_curve(
            bin_power_curve(df.loc[new_candidates], speed_col=speed_col, power_col=power_col),
            rated_kw=rated_kw)
        if try_curve.empty:
            break          # 筛没了就保留上一轮结果，不返回空曲线
        candidates, curve = new_candidates, try_curve
        table = bin_power_curve(df.loc[candidates], speed_col=speed_col, power_col=power_col)
    return {"table": table, "curve": curve, "keep_mask": candidates}


def evaluate_wind(df: pd.DataFrame, power_col: str = "power_kw",
                  speed_col: str = "wind_speed", rated_kw: float = C.WIND_RATED_KW) -> dict:
    """完整风电评估，返回分箱表、理论曲线、残差与运行指标。

    缺 `status` 列（v0.1.34）：无法按状态码筛选正常运行样本 → 用残差筛异常点的稳健拟合
    （`fit_robust_curve`），并在返回字典 `degraded=["status"]` 标记；有 status 时逐行不变。
    """
    if df is None or len(df) == 0:
        return {"bin_table": pd.DataFrame(), "curve": pd.DataFrame(),
                "residuals": np.array([]), "summary": {}}
    # 缺少必要列时返回安全空结果，避免上传残缺数据崩溃
    if speed_col not in df.columns or power_col not in df.columns:
        return {"bin_table": pd.DataFrame(), "curve": pd.DataFrame(),
                "residuals": np.array([]), "theoretical": np.zeros(len(df)),
                "summary": {}}

    has_status = "status" in df.columns
    if has_status:
        op = filter_operating(df, power_col=power_col)
        table = bin_power_curve(op, speed_col=speed_col, power_col=power_col)
        curve = fit_theoretical_curve(table, rated_kw=rated_kw)
        fit_mask = op.index
    else:
        robust = fit_robust_curve(df, speed_col=speed_col, power_col=power_col, rated_kw=rated_kw)
        table, curve, keep = robust["table"], robust["curve"], robust["keep_mask"]
        fit_mask = df.index[keep.to_numpy()]

    theo_all = theoretical_power(df[speed_col].to_numpy(dtype=float), curve)
    resid = df[power_col].to_numpy(dtype=float) - theo_all

    # 拟合优度：有 status 时只在正常运行样本上算（原口径）；缺 status 时在拟合内点上算
    op_mask = df[power_col].notna() & (df[power_col] > 0)
    if has_status:
        op_mask &= df["status"] == C.STATUS_NORMAL
    r2_mask = op_mask if has_status else df.index.isin(fit_mask)
    r2 = M.r2_score_np(df.loc[r2_mask, power_col], theo_all[np.asarray(r2_mask)]) if r2_mask.any() else 0.0

    cf = M.capacity_factor(df[power_col], rated_kw)
    full_hours = M.equivalent_full_load_hours(df[power_col], rated_kw)

    summary = {
        "容量因子": round(cf, 4),
        "等效满发小时": round(full_hours, 1),
        "总发电量_kWh": round(M.energy_kwh(df[power_col]), 1),
        "功率曲线R2": round(r2, 4),
        "运行样本数": int(op_mask.sum()),
        "总分箱数": int(len(table)),
        "曲线拟合样本数": int(len(fit_mask)),
    }
    # 分箱质量诊断（新增键，向后兼容）
    bq = bin_quality(table)
    summary["分箱覆盖率"] = bq["coverage"]
    summary["低样本箱数"] = bq["low_count_bins"]
    summary["空箱数"] = bq["empty_bins"]
    # Weibull 风速分布拟合（用原始风速序列，不做功率筛选）
    wf = fit_weibull(df[speed_col].to_numpy(dtype=float))
    summary["Weibull_k"] = wf["k"]
    summary["Weibull_c"] = wf["c"]
    # 理论容量因子 vs 实际容量因子对标（gap 为正表示实际受损失影响）
    # 不传 hours：实际 CF 按数据实际有效小时数（= 有效功率点个数）计算，与 summary["容量因子"] 同口径
    cg = capacity_factor_gap(df[speed_col], df[power_col], rated_kw=rated_kw)
    summary["理论容量因子"] = cg["cf_theoretical"]
    summary["容量因子差距"] = cg["gap"]
    return {
        "bin_table": table,
        "curve": curve,
        "residuals": resid,
        "theoretical": theo_all,
        "summary": summary,
        "degraded": [] if has_status else ["status"],
    }


def bin_quality(bin_table: pd.DataFrame, min_count: int = C.WIND_BIN_MIN_COUNT,
                v_in: float = C.WIND_CUT_IN, v_out: float = C.WIND_CUT_OUT) -> dict:
    """分箱质量诊断（口径见 docs/FORMULAS.md §1.4.1）。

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
