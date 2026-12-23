"""数据接入与清洗工具。

提供时间解析、排序去重、缺失处理、物理越限置 NaN，以及数据质量摘要。
不依赖任何真实数据源，CSV/DataFrame 均可接入。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config as C


# ----------------------------------------------------------------------
# 物理边界（越限置 NaN）
# ----------------------------------------------------------------------
WIND_BOUNDS = {
    "wind_speed": (0.0, 60.0),
    "power_kw": (0.0, C.WIND_RATED_KW * 1.3),
    "pitch_deg": (-5.0, 90.0),
    "rotor_rpm": (0.0, 25.0),
    "ambient_temp": (-50.0, 60.0),
}

PV_BOUNDS = {
    "ghi": (0.0, 1400.0),
    "poa": (0.0, 1600.0),
    "module_temp": (-40.0, 90.0),
    "dc_power_kw": (0.0, C.PV_CAPACITY_KWP * 1.3),
    "ac_power_kw": (0.0, C.PV_CAPACITY_KWP * 1.3),
}


@dataclass
class QualitySummary:
    """数据质量摘要。"""
    n_records: int = 0
    time_start: str | None = None
    time_end: str | None = None
    missing_rate: dict = field(default_factory=dict)
    status_counts: dict = field(default_factory=dict)
    n_duplicates: int = 0
    n_out_of_range: int = 0

    def as_dict(self) -> dict:
        return {
            "记录数": self.n_records,
            "起始时间": self.time_start,
            "结束时间": self.time_end,
            "重复行": self.n_duplicates,
            "越限置NaN数": self.n_out_of_range,
            "缺失率": {k: round(v, 4) for k, v in self.missing_rate.items()},
            "状态计数": self.status_counts,
        }


def _coerce_time(df: pd.DataFrame, time_col: str = "timestamp") -> pd.DataFrame:
    df = df.copy()
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    return df


# 各场站类型的必需 / 可选列
REQUIRED_COLS = {
    "wind": ["timestamp", "wind_speed", "power_kw"],
    "pv": ["timestamp", "poa", "ac_power_kw"],
}


def validate_schema(df: pd.DataFrame, kind: str) -> list[str]:
    """校验上传数据的列是否满足最低要求。

    返回缺失的必需列列表；为空表示通过。用于看板/脚本给出友好报错，
    避免「上传错文件 → 静默清洗成空表」这种无提示失败。
    """
    required = REQUIRED_COLS.get(kind, ["timestamp"])
    return [c for c in required if c not in df.columns]


def clean_frame(df: pd.DataFrame,
                time_col: str = "timestamp",
                bounds: dict | None = None,
                drop_dup: bool = True) -> tuple[pd.DataFrame, QualitySummary]:
    """通用清洗：时间解析 → 排序 → 去重 → 越限置 NaN。

    返回 (清洗后 DataFrame, 质量摘要)。缺失不填，保留 NaN 由下游决定策略。
    """
    summary = QualitySummary()
    if df is None or len(df) == 0:
        return df.copy() if df is not None else pd.DataFrame(), summary
    # 缺时间列时无法做时序清洗，直接报错而不是静默清空
    if time_col not in df.columns:
        raise ValueError(f"缺少时间列 `{time_col}`，无法清洗")

    out = _coerce_time(df, time_col)
    out = out.dropna(subset=[time_col]).sort_values(time_col)

    if drop_dup:
        before = len(out)
        out = out.drop_duplicates(subset=[time_col] + _id_cols(out), keep="first")
        summary.n_duplicates = before - len(out)

    if bounds:
        n_oob = 0
        for col, (lo, hi) in bounds.items():
            if col in out.columns:
                bad = (out[col] < lo) | (out[col] > hi)
                n_oob += int(bad.sum())
                out.loc[bad, col] = np.nan
        summary.n_out_of_range = n_oob

    out = out.reset_index(drop=True)

    summary.n_records = len(out)
    if len(out):
        summary.time_start = str(out[time_col].min())
        summary.time_end = str(out[time_col].max())
    summary.missing_rate = {c: float(out[c].isna().mean()) for c in out.columns}
    if "status" in out.columns:
        summary.status_counts = {str(k): int(v) for k, v in out["status"].value_counts().items()}
    elif "inverter_status" in out.columns:
        summary.status_counts = {str(k): int(v) for k, v in out["inverter_status"].value_counts().items()}
    return out, summary


def _id_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in ("turbine_id", "plant_id") if c in df.columns]


def fill_missing(df: pd.DataFrame, cols: list[str], method: str = "interpolate") -> pd.DataFrame:
    """缺失处理：线性插值或前向填充（时间序列）。"""
    out = df.copy()
    for c in cols:
        if c not in out.columns:
            continue
        if method == "interpolate":
            out[c] = out[c].interpolate(method="linear", limit_direction="both")
        elif method == "ffill":
            out[c] = out[c].ffill().bfill()
        elif method == "zero":
            out[c] = out[c].fillna(0.0)
    return out


def basic_stats(df: pd.DataFrame, col: str) -> dict:
    """单列基础统计。"""
    if col not in df.columns or df[col].dropna().empty:
        return {"count": 0}
    s = df[col].dropna()
    return {
        "count": int(s.count()),
        "mean": float(s.mean()),
        "median": float(s.median()),
        "std": float(s.std()),
        "min": float(s.min()),
        "max": float(s.max()),
    }
