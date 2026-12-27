"""异常诊断：规则 + 统计 + IsolationForest 混合检测。

严格不使用 true_label 作为输入特征。输出 pred_label 与 anomaly_score。
标签集合沿用 config.LABELS：normal / curtailment / shutdown / underperform / sensor_drift。

检测思路（风电）：
- shutdown   ：状态停机，或功率≈0 且风速>切入；
- curtailment：状态限电，或功率被明显平坦截断；
- sensor_drift：风速-转速关系异常（风速偏高但转速/功率明显偏低）；
- underperform：相对分箱理论功率残差显著为负；
- IsolationForest：对残差与工况多维打分，捕获未知异常。

检测思路（光伏）：
- shutdown   ：状态停机，或白天辐照>阈值而 AC≈0；
- curtailment：状态限电，或 AC 被平坦截断；
- sensor_drift：实测 GHI/POA 显著高于晴空期望（辐照传感器正偏导致 PR 虚低）；
- underperform：PR 显著低于白天基准分位；
- IsolationForest：多维残差打分。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from . import config as C
from . import wind_model as WM
from . import pv_model as PM


# ----------------------------------------------------------------------
# 工具
# ----------------------------------------------------------------------
def _interp_curve(x_ref, y_ref, x_query) -> np.ndarray:
    """基于参考点的线性插值（同一 x 的多个参考点先取 y 均值 → 跨平台确定，见 FORMULAS §3.7）。

    为什么不能直接 `np.argsort(x_ref)`：参考 x（转速）有大量重复值（满发 15 rpm 就有 533 个点），
    而 numpy 的默认排序对相等元素的相对顺序不保证与平台无关（Windows/Linux 排序实现不同），
    导致同一 rpm 对应到不同 y，风速-转速一致性残差在不同平台出现差异（2023-08-13 等 3 条样本的
    预测标签翻转，drift 召回 0.80 vs 0.7943）。对重复 x 取 y 均值后排序唯一，结果与平台无关。
    """
    x_ref = np.asarray(x_ref, dtype=float)
    y_ref = np.asarray(y_ref, dtype=float)
    q = np.asarray(x_query, dtype=float)
    if x_ref.size == 0:
        return np.full(q.shape, np.nan, dtype=float)
    ux, inv = np.unique(x_ref, return_inverse=True)   # ux 已升序且唯一
    y = y_ref.astype(float)
    finite = np.isfinite(y)
    sums = np.bincount(inv, weights=np.where(finite, y, 0.0))
    cnt = np.bincount(inv, weights=finite.astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        agg = np.where(cnt > 0, sums / cnt, np.nan)
    return np.interp(q, ux, agg)


def _col(out: pd.DataFrame, name: str, default: float = 0.0) -> np.ndarray:
    """安全取列：缺失时返回默认值数组，避免上传数据缺列崩溃。"""
    n = len(out)
    if name in out.columns:
        return pd.to_numeric(out[name], errors="coerce").to_numpy(dtype=float)
    return np.full(n, float(default), dtype=float)


def _has_cols(df: pd.DataFrame, *names: str) -> bool:
    return all(c in df.columns for c in names)


def _mark_degraded(out: pd.DataFrame, cols) -> pd.DataFrame:
    """把缺失的诊断字段写进 `out.attrs['degraded']`，让降级可见（不静默把缺列当 0）。"""
    out.attrs["degraded"] = list(cols)
    return out


def _if_scores(X: np.ndarray, seed: int = C.RANDOM_SEED) -> np.ndarray:
    """IsolationForest 异常分数（越高越异常，归一化到 0~1）。"""
    if X.shape[0] < 10:
        return np.zeros(X.shape[0])
    X = np.nan_to_num(X, nan=0.0)
    model = IsolationForest(n_estimators=120, contamination="auto",
                            random_state=seed, n_jobs=1)
    model.fit(X)
    raw = -model.score_samples(X)  # 越大越异常
    lo, hi = raw.min(), raw.max()
    if hi - lo < 1e-12:
        return np.zeros_like(raw)
    return (raw - lo) / (hi - lo)


# ----------------------------------------------------------------------
# 风电异常检测
# ----------------------------------------------------------------------
def detect_wind(df: pd.DataFrame, ev: dict | None = None) -> pd.DataFrame:
    """风电异常检测，返回含 pred_label / anomaly_score 的副本。

    ev：可选，传入已算好的 `wind_model.evaluate_wind(df)` 结果，避免重复拟合曲线。
    """
    out = df.copy()
    n = len(out)
    pred = np.array(["normal"] * n, dtype=object)
    score = np.zeros(n, dtype=float)

    if n == 0:
        out["pred_label"] = pred
        out["anomaly_score"] = score
        return _mark_degraded(out, [])

    # 必要条件：风速与功率。缺失则无法诊断，全部按 normal 返回并给出提示列。
    if not _has_cols(out, "wind_speed", "power_kw"):
        out["pred_label"] = pred
        out["anomaly_score"] = score
        missing = [c for c in ("wind_speed", "power_kw") if c not in df.columns]
        return _mark_degraded(out, missing)

    ws = _col(out, "wind_speed")
    power = _col(out, "power_kw")
    # 缺 rotor_rpm 时不能当 0：0 会落入「转速≈0」的掩蔽漂移 / 停机判据 → 静默过度诊断。
    # 因此只用空数组占位，凡依赖转速的判据在缺列时显式跳过。
    has_rpm = "rotor_rpm" in out.columns
    rpm = _col(out, "rotor_rpm") if has_rpm else np.full(n, np.nan, dtype=float)
    status = out["status"].to_numpy() if "status" in out.columns else np.zeros(n, dtype=int)
    has_status = "status" in out.columns
    # 缺 status 时不能把「缺失」当「状态正常」：凡以 status==NORMAL 为前提的判据
    # （掩蔽式漂移）必须显式跳过；不依赖状态的残差类判据照常启用。
    status_normal = (status == C.STATUS_NORMAL) if has_status else np.ones(n, dtype=bool)

    # 1) 拟合理论功率曲线（仅用正常运行样本，不用 true_label）；可复用外部已算结果
    _ev = ev if ev is not None else WM.evaluate_wind(out)
    curve = _ev["curve"]
    theo = WM.theoretical_power(ws, curve)
    resid = power - theo
    # 风速-转速基准（正常运行样本）：转速反查风速，衡量传感器一致性
    op_mask = (status == C.STATUS_NORMAL) & (power > 0) & (rpm > 1) & (rpm < 16.5)
    ws_resid = np.zeros(n, dtype=float)
    if has_rpm and op_mask.sum() >= 10:
        ws_implied = _interp_curve(rpm[op_mask], ws[op_mask], rpm)
        ws_resid = ws - ws_implied

    # IsolationForest 多维打分（不含任何真实标签）；缺 rotor_rpm 时只用 4 个可用维度
    # （有 rpm 时保持原有特征顺序，保证行为与修复前逐行一致）
    cols_if = [resid, ws, power] + ([rpm] if has_rpm else []) + [ws_resid]
    feat = np.column_stack(cols_if)
    if_score = _if_scores(feat)
    score = np.maximum(score, if_score)

    # 2) 规则优先级标注
    # 掩蔽式传感器漂移：低风速经正偏后越过切入，测得风速≥切入但功率≈0、转速≈0，
    #   而 SCADA 状态仍为正常。真停机 status==2，故以「状态正常」区分，避免误判。
    #   必须在停机规则前判定，否则会先落入 shutdown 分支。
    #   缺 rotor_rpm 或 status 时显式跳过：不能把缺失当 0/正常（否则正常近切入样本会被误判为漂移）。
    m_masked = (has_rpm & has_status & (status == C.STATUS_NORMAL) & (power <= 1.0) &
                (ws >= C.WIND_CUT_IN) & (rpm <= 0.5))
    pred[m_masked] = "sensor_drift"

    # shutdown：状态停机，或功率≈0 且风速达切入、转速停止（转速判据缺 rotor_rpm 时跳过）
    m_shutdown = ((status == C.STATUS_SHUTDOWN) |
                  (has_rpm & (power <= 1.0) & (ws >= C.WIND_CUT_IN) & (rpm <= 0.5)))
    pred[m_shutdown & (pred == "normal")] = "shutdown"
    # curtailment：状态码限电
    m_curtail = (status == C.STATUS_CURTAIL)
    pred[m_curtail & (pred == "normal")] = "curtailment"

    # sensor_drift：状态正常但风速读数与转速/功率关系显著不一致（测量偏差）
    #   典型：未满发时风速虚高（ws_resid 偏大，转速无法对应），或功率残差显著为负
    #   注：满发附近转速饱和，ws_resid 会自然偏大，故仅在功率未满发时启用该判据
    #   缺 rotor_rpm 时 ws_resid 不可得，只保留「功率残差显著为负」这一条（不依赖转速）。
    under_kw = C.DRIFT_UNDERPERF_RATIO * C.WIND_RATED_KW
    m_ws_resid = (has_rpm & (power < 0.9 * C.WIND_RATED_KW) & (ws_resid > C.DRIFT_WS_RESID_MPS))
    m_drift = (status_normal & (ws >= C.WIND_CUT_IN) &
               (m_ws_resid | (resid < -under_kw)))
    pred[m_drift & (pred == "normal")] = "sensor_drift"

    # underperform：降容状态 或 残差显著为负（未归入漂移/停机/限电）
    m_under = ((status == C.STATUS_DERATED) |
               (resid < -under_kw)) & \
              (pred == "normal")
    pred[m_under] = "underperform"

    # IsolationForest 捕获的未知异常（未被规则覆盖）：高分数 => underperform 兜底
    m_unknown = (pred == "normal") & (if_score > 0.85)
    pred[m_unknown] = "underperform"

    out["pred_label"] = pred
    out["anomaly_score"] = np.round(score, 4)
    out["residual_kw"] = np.round(resid, 3)
    missing = [c for c in ("rotor_rpm", "status") if c not in df.columns]
    return _mark_degraded(out, missing)


# ----------------------------------------------------------------------
# 光伏异常检测
# ----------------------------------------------------------------------
def expected_clear_sky_ghi(ts: pd.Series) -> np.ndarray:
    """按时间推算晴空期望 GHI（与合成模型同构，用于识别辐照传感器漂移）。"""
    t = pd.to_datetime(ts)
    hour = t.dt.hour.to_numpy(dtype=float)
    doy = t.dt.day_of_year.to_numpy(dtype=float)
    alt = np.clip(np.sin(np.pi * (hour - 6) / 12.0), 0.0, None)
    season = 0.75 + 0.35 * np.sin(2 * np.pi * (doy - 80) / 365.0)
    return 1000.0 * alt * season


def detect_pv(df: pd.DataFrame) -> pd.DataFrame:
    """光伏异常检测，返回含 pred_label / anomaly_score 的副本。

    缺可选诊断列时**显式跳过依赖该列的判据**并在 attrs["degraded"] 标记（v0.1.28）：
    - 缺 dc_power_kw：dc_yield / 产额漂移判据、逆变器效率判据不可得 → 跳过；欠性能基准改用 PR 中位。
    - 缺 module_temp：温度归一化产额比不可得 → 只保留 GHI 超晴空判据（不拿未归一化产额凑）。
    - 缺 inverter_status：状态码相关判据（限电/降容/停机状态分支）跳过；辐照/产额证据类判据照常。
    """
    out = df.copy()
    n = len(out)
    pred = np.array(["normal"] * n, dtype=object)
    score = np.zeros(n, dtype=float)
    if n == 0:
        out["pred_label"] = pred
        out["anomaly_score"] = score
        return _mark_degraded(out, [])

    # 必要条件：poa 与 ac_power_kw。缺失则无法诊断，全部按 normal 返回。
    if not _has_cols(out, "poa", "ac_power_kw"):
        out["pred_label"] = pred
        out["anomaly_score"] = score
        missing = [c for c in ("poa", "ac_power_kw") if c not in df.columns]
        return _mark_degraded(out, missing)

    poa = _col(out, "poa")
    ac = _col(out, "ac_power_kw")
    # 缺列不能取默认 0 冒充：dc 全 0 会让 dc_yield=0 → 产额判据对正常白天样本全量误报。
    has_dc = "dc_power_kw" in out.columns
    has_temp = "module_temp" in out.columns
    has_status = "inverter_status" in out.columns
    has_ghi = "ghi" in out.columns
    dc = _col(out, "dc_power_kw") if has_dc else np.full(n, np.nan, dtype=float)
    status = out["inverter_status"].to_numpy() if has_status else np.full(n, -1, dtype=int)
    # 缺 status 时无法验证「状态正常」前提：以「不排除」处理（证据类判据照常），状态码判据跳过
    status_normal = (status == C.STATUS_NORMAL) if has_status else np.ones(n, dtype=bool)

    work = PM.add_pr_columns(out)
    pr = work["pr"].to_numpy(dtype=float)
    ref = work["ref_kwh"].to_numpy(dtype=float)

    # 系统标称产额：直流功率 / 参考发电量（发电侧实际效率，避开辐照传感器偏差）
    with np.errstate(divide="ignore", invalid="ignore"):
        dc_yield = np.where(ref > 1e-6, dc / ref, np.nan)

    # 辐照传感器偏差只能靠 ghi 判断；缺列时退化为不启用该判据
    if has_ghi:
        cs = expected_clear_sky_ghi(out["timestamp"])
        ghi = _col(out, "ghi")
        ghi_excess = np.where(cs > 50, ghi / np.maximum(cs, 1e-6), 1.0)
    else:
        ghi_excess = np.ones(n, dtype=float)

    # 产额基准：仅状态正常白天样本的中位 dc_yield（缺 dc 时用正常白天 PR 中位作降级基准）
    day_mask = (ref > 1e-6) & np.isfinite(pr)
    normal_day = day_mask & status_normal
    if has_dc:
        y_base = float(np.nanmedian(dc_yield[normal_day])) if normal_day.sum() > 5 else 0.9
    else:
        y_base = float(np.nanmedian(pr[normal_day])) if normal_day.sum() > 5 else 0.8
    y_base = max(y_base, 0.5) if np.isfinite(y_base) else 0.8

    # 温度归一化产额：把产额按组件温度折算到 25℃ 基准，抵消高温折减造成的
    # "正常但产额偏低"假象（否则高辐照时段正常样本会被误判为漂移）。
    # ratio = dc_yield / (k · derate)，k 由正常白天样本校准（使中位 ratio≈1）。
    # 缺 dc 或 module_temp 时此判据不可得 → 置 NaN 显式跳过（不用未归一化的原始产额凑阈值）。
    if has_dc and has_temp and normal_day.sum() > 5:
        tmod = _col(out, "module_temp")
        derate = np.clip(1.0 + C.PV_TEMP_COEFF * (tmod - C.PV_STC_TEMP), 0.5, 1.1)
        with np.errstate(invalid="ignore"):
            k_cal = np.nanmedian(dc_yield[normal_day] / derate[normal_day])
        k_cal = k_cal if np.isfinite(k_cal) and k_cal > 1e-6 else 1.0
        with np.errstate(invalid="ignore"):
            yield_ratio = dc_yield / (k_cal * derate)
    else:
        yield_ratio = np.full(n, np.nan, dtype=float)

    # IsolationForest：只放实际可用的维度（全列时顺序与修复前一致）
    feat_cols = [pr, poa, ac]
    if has_ghi:
        feat_cols.append(ghi_excess)
    if has_dc:
        feat_cols.append(dc_yield)
    feat_cols.append(np.where(day_mask, 1.0, 0.0))
    if_score = _if_scores(np.column_stack(feat_cols))
    score = np.maximum(score, if_score)

    # shutdown（状态码缺列时只留「白天 AC≈0」的物理判据）
    m_shutdown = ((status == C.STATUS_SHUTDOWN) if has_status else np.zeros(n, dtype=bool)) | \
                 ((ac <= 1.0) & (poa > 150.0))
    pred[m_shutdown] = "shutdown"
    # curtailment（缺 inverter_status 时无依据，跳过）
    m_curtail = (status == C.STATUS_CURTAIL) if has_status else np.zeros(n, dtype=bool)
    pred[m_curtail & ~m_shutdown] = "curtailment"
    # sensor drift：辐照/辐照度传感器正偏（GHI 超晴空期望）或产额异常。
    #   产额判据用「温度归一化产额比 ratio」，而非原始 dc_yield——避免高温时段正常样本被误判。
    #   ghi 缺失时 ghi_excess 恒为 1，不会触发前一条判据，只剩产额判据。
    #   缺 dc 或 module_temp 时 yield_ratio 为 NaN（不可得）→ 只剩 GHI 判据，不拿未归一化产额凑。
    m_drift = ((status_normal & (poa > C.PV_DAY_POA_MIN) &
                ((ghi_excess > C.PV_DRIFT_GHI_EXCESS) |
                 (np.isfinite(yield_ratio) & (yield_ratio < C.PV_DRIFT_YIELD_RATIO))))
               & ~m_shutdown & ~m_curtail)
    pred[m_drift & (pred == "normal")] = "sensor_drift"
    # underperform：降容状态、逆变器效率异常 或 白天 PR 显著低于基准（且未被判漂移）
    # 缺 dc 时逆变器效率不可得（inv=NaN），该子判据自然不触发；状态码缺列时降容分支跳过。
    inv = PM.inverter_efficiency(dc, ac)
    with np.errstate(invalid="ignore"):
        m_under = ((((status == C.STATUS_DERATED) if has_status else np.zeros(n, dtype=bool)) |
                    (day_mask & np.isfinite(inv) & (inv < C.PV_UNDER_INV_EFF)) |
                    ((pr < y_base - C.PV_UNDER_PR_MARGIN) & day_mask))
                   & (pred == "normal"))
    pred[m_under] = "underperform"
    # IF 未知异常兜底：完整列时维持原口径；缺 dc/module_temp 时产额特征不稳定（IF 只在
    # 少量可用维度上打分，尾部略高），只把非常高的分数（>0.95）才兜底为 underperform。
    if_thr = 0.85 if (has_dc and has_temp) else 0.95
    m_unknown = (pred == "normal") & day_mask & (if_score > if_thr)
    pred[m_unknown] = "underperform"

    out["pred_label"] = pred
    out["anomaly_score"] = np.round(score, 4)
    out["pr"] = np.round(pr, 4)
    missing = [c for c in ("dc_power_kw", "module_temp", "ghi", "inverter_status") if c not in df.columns]
    return _mark_degraded(out, missing)


# ----------------------------------------------------------------------
# 统一入口
# ----------------------------------------------------------------------
def detect(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """按类型分发异常检测。kind in {wind, pv}。"""
    if kind == "wind":
        return detect_wind(df)
    if kind == "pv":
        return detect_pv(df)
    raise ValueError(f"未知类型: {kind}")


def attribution_summary(detected: pd.DataFrame, true_col: str = "true_label",
                        pred_col: str = "pred_label") -> dict:
    """按类统计 TP/FP/FN（**仅离线评估**，用 true_label 作对照，禁止作检测输入）。

    二分类口径：正常 vs 异常（任一非 normal 即异常）。
    返回 {tp, fp, fn, precision, recall, per_class: {label: {tp, fp, fn, recall, precision}}}。
    无有效标签（缺列或全 NaN）时返回空 dict。
    """
    if detected is None or len(detected) == 0 or true_col not in detected.columns or pred_col not in detected.columns:
        return {}
    df = detected[[true_col, pred_col]].dropna()
    if df.empty:
        return {}
    yt = df[true_col].to_numpy(dtype=object)
    yp = df[pred_col].to_numpy(dtype=object)
    yt_bin = yt != "normal"
    yp_bin = yp != "normal"
    tp = int((yt_bin & yp_bin).sum())
    fp = int((~yt_bin & yp_bin).sum())
    fn = int((yt_bin & ~yp_bin).sum())
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0

    per_class = {}
    for lab in C.LABELS:
        t = yt == lab
        p = yp == lab
        c_tp = int((t & p).sum())
        c_fp = int((~t & p).sum())
        c_fn = int((t & ~p).sum())
        per_class[lab] = {
            "tp": c_tp, "fp": c_fp, "fn": c_fn,
            "recall": round(c_tp / (c_tp + c_fn), 4) if (c_tp + c_fn) > 0 else None,
            "precision": round(c_tp / (c_tp + c_fp), 4) if (c_tp + c_fp) > 0 else None,
        }
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(precision, 4), "recall": round(recall, 4),
        "per_class": per_class,
    }


def attribution_frame(attr: dict) -> pd.DataFrame:
    """把 attribution_summary 结果转为「类别/TP/FP/FN/召回/精确」表，供看板/报告展示。

    无数据时返回空表（带固定列）。仅离线评估用途。
    """
    cols = ["类别", "TP", "FP", "FN", "召回率", "精确率"]
    if not attr or "per_class" not in attr:
        return pd.DataFrame(columns=cols)
    rows = []
    for lab, v in attr["per_class"].items():
        rows.append({
            "类别": lab, "TP": v["tp"], "FP": v["fp"], "FN": v["fn"],
            "召回率": v["recall"], "精确率": v["precision"],
        })
    return pd.DataFrame(rows, columns=cols)
