"""通用评估指标。

包含风电容量因子、等效满发小时，以及异常检测的
二分类与多分类混淆指标。全部纯函数，便于离线测试。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)


# ----------------------------------------------------------------------
# 风电运行指标
# ----------------------------------------------------------------------
def capacity_factor(power_kw, rated_kw: float, n_hours: int | None = None) -> float:
    """容量因子 = 实际发电量 / (额定功率 × 时长)。"""
    power = np.asarray(power_kw, dtype=float)
    power = power[~np.isnan(power)]
    if rated_kw <= 0 or power.size == 0:
        return 0.0
    hours = n_hours if n_hours is not None else power.size
    if hours <= 0:
        return 0.0
    return float(np.sum(power) / (rated_kw * hours))


def equivalent_full_load_hours(power_kw, rated_kw: float) -> float:
    """等效满发小时 = 发电量 / 额定功率。"""
    power = np.asarray(power_kw, dtype=float)
    power = power[~np.isnan(power)]
    if rated_kw <= 0 or power.size == 0:
        return 0.0
    return float(np.sum(power) / rated_kw)


def energy_kwh(power_kw) -> float:
    """逐小时功率求和即 kWh。"""
    power = np.asarray(power_kw, dtype=float)
    power = power[~np.isnan(power)]
    return float(np.sum(power))


def r2_score_np(y_true, y_pred) -> float:
    """决定系数 R²（手写，避免依赖外部实现差异）。"""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = ~(np.isnan(y_true) | np.isnan(y_pred))
    y_true, y_pred = y_true[mask], y_pred[mask]
    if y_true.size < 2:
        return 0.0
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    if ss_tot <= 0:
        return 0.0
    return float(1.0 - ss_res / ss_tot)


# ----------------------------------------------------------------------
# 异常检测指标
# ----------------------------------------------------------------------
def binary_metrics(y_true_labels, y_pred_labels) -> dict:
    """正常 vs 异常 二分类指标。正常视为负类，异常视为正类。"""
    yt = np.asarray(y_true_labels, dtype=object).ravel()
    yp = np.asarray(y_pred_labels, dtype=object).ravel()
    if yt.size == 0 or yp.size == 0:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0,
                "support_anomaly": 0, "support_normal": 0}
    n = min(yt.size, yp.size)
    yt, yp = yt[:n], yp[:n]
    yt_bin = (yt != "normal").astype(int)
    yp_bin = (yp != "normal").astype(int)
    return {
        "precision": float(precision_score(yt_bin, yp_bin, zero_division=0)),
        "recall": float(recall_score(yt_bin, yp_bin, zero_division=0)),
        "f1": float(f1_score(yt_bin, yp_bin, zero_division=0)),
        "support_anomaly": int(yt_bin.sum()),
        "support_normal": int((yt_bin == 0).sum()),
    }


def multiclass_metrics(y_true_labels, y_pred_labels, labels=None) -> dict:
    """多分类 macro F1 与各类召回。"""
    yt = np.asarray(y_true_labels, dtype=object).ravel()
    yp = np.asarray(y_pred_labels, dtype=object).ravel()
    n = min(yt.size, yp.size)
    yt, yp = yt[:n], yp[:n]
    if yt.size == 0:
        return {"macro_f1": 0.0, "per_class_recall": {}, "labels": list(labels or [])}
    if labels is None:
        labels = sorted(set(yt) | set(yp))
    labels = list(labels)
    macro_f1 = float(f1_score(yt, yp, labels=labels, average="macro", zero_division=0))
    per_class_recall = {}
    for lab in labels:
        mask = yt == lab
        if mask.sum() == 0:
            per_class_recall[lab] = None
        else:
            per_class_recall[lab] = float((yp[mask] == lab).mean())
    return {
        "macro_f1": macro_f1,
        "per_class_recall": per_class_recall,
        "labels": labels,
    }


def confusion(y_true_labels, y_pred_labels, labels=None) -> pd.DataFrame:
    """混淆矩阵 DataFrame（行=真实，列=预测）。"""
    yt = np.asarray(y_true_labels, dtype=object).ravel()
    yp = np.asarray(y_pred_labels, dtype=object).ravel()
    n = min(yt.size, yp.size)
    yt, yp = yt[:n], yp[:n]
    if labels is None:
        labels = sorted(set(yt) | set(yp))
    labels = list(labels)
    if yt.size == 0:
        return pd.DataFrame(index=labels, columns=labels).fillna(0).astype(int)
    cm = confusion_matrix(yt, yp, labels=labels)
    return pd.DataFrame(cm, index=labels, columns=labels)


def anomaly_by_month(detected: pd.DataFrame, pred_col: str = "pred_label",
                     time_col: str = "timestamp", labels=None) -> pd.DataFrame:
    """按 pred_label × 月份统计异常计数（口径见 docs/FORMULAS.md §3.2）。

    返回列为 `month` + 各标签（含 normal）的计数；无 pred_label/timestamp 时返回空表。
    """
    if detected is None or len(detected) == 0 or pred_col not in detected.columns or time_col not in detected.columns:
        return pd.DataFrame()
    df = detected[[time_col, pred_col]].dropna()
    if df.empty:
        return pd.DataFrame()
    ts = pd.to_datetime(df[time_col], errors="coerce")
    df = df.loc[ts.notna()].copy()
    if df.empty:
        return pd.DataFrame()
    df["month"] = ts.loc[ts.notna()].dt.to_period("M").astype(str)
    if labels is None:
        labels = sorted(df[pred_col].unique())
    labels = list(labels)
    tab = pd.crosstab(df["month"], df[pred_col])
    for lab in labels:
        if lab not in tab.columns:
            tab[lab] = 0
    tab = tab[labels].reset_index().rename_axis(None, axis=1)
    return tab


def evaluate_detection(df: pd.DataFrame, true_col: str = "true_label",
                       pred_col: str = "pred_label", labels=None) -> dict:
    """综合评估：返回二分类、多分类、混淆矩阵。"""
    if df is None or len(df) == 0 or true_col not in df.columns or pred_col not in df.columns:
        return {"binary": {}, "multiclass": {}, "confusion": pd.DataFrame()}
    # 预测缺失（未检测）的行不应参与评估，避免 NaN 标签污染指标
    valid = df[true_col].notna() & df[pred_col].notna()
    if not valid.any():
        return {"binary": {}, "multiclass": {}, "confusion": pd.DataFrame()}
    df = df.loc[valid]
    return {
        "binary": binary_metrics(df[true_col], df[pred_col]),
        "multiclass": multiclass_metrics(df[true_col], df[pred_col], labels=labels),
        "confusion": confusion(df[true_col], df[pred_col], labels=labels),
    }
