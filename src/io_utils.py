"""数据接入与清洗工具。

提供时间解析、排序去重、缺失处理、物理越限置 NaN，以及数据质量摘要。
不依赖任何真实数据源，CSV/DataFrame 均可接入。
"""
from __future__ import annotations

import io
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
    n_invalid_time: int = 0
    n_invalid_numeric: int = 0

    def as_dict(self) -> dict:
        return {
            "记录数": self.n_records,
            "起始时间": self.time_start,
            "结束时间": self.time_end,
            "重复行": self.n_duplicates,
            "越限置NaN数": self.n_out_of_range,
            "时间无效行": self.n_invalid_time,
            "数值无效置NaN数": self.n_invalid_numeric,
            "缺失率": {k: round(v, 4) for k, v in self.missing_rate.items()},
            "状态计数": self.status_counts,
        }


def _coerce_time(df: pd.DataFrame, time_col: str = "timestamp") -> pd.DataFrame:
    df = df.copy()
    # 混合格式（如 '2023-01-01 00:00' 与 '2023/01/01 01:00'）逐一解析，避免整列变 NaT
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce", format="mixed")
    return df


# 需要数值化的测量列（字符串数字 / 非法文本混入时统一转换，非法值置 NaN 并计数）
NUMERIC_COLS = (
    "wind_speed", "power_kw", "pitch_deg", "rotor_rpm", "ambient_temp",
    "ghi", "poa", "module_temp", "dc_power_kw", "ac_power_kw",
    "status", "inverter_status",
)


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


def empty_required_cols(df: pd.DataFrame, kind: str) -> list[str]:
    """返回「列存在但整列无有效数值」的必需列（不含 timestamp）。

    用于区分「列名缺失」（validate_schema）与「列在但全 NaN / 全脏值 / 全越限」：
    后者经 clean_frame 会被洗成一张「看起来正常的表」，下游按全 NaN 算出零损失/空曲线，
    给出「成功但全是 0」的假结果。CLI 与看板共用此判据，避免双份逻辑漂移。
    """
    if df is None:
        return []
    out = []
    for c in REQUIRED_COLS.get(kind, ["timestamp"]):
        if c == "timestamp" or c not in df.columns:
            continue
        if df[c].notna().sum() == 0:
            out.append(c)
    return out


def _decode_bytes(raw: bytes) -> str:
    """把 CSV 原始字节解码为文本，兼容 BOM / UTF-8 / GBK 等常见编码。"""
    for enc in ("utf-8-sig", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    # 兜底：UTF-8 忽略非法字节，保证能读出来而不是抛错
    return raw.decode("utf-8", errors="ignore")


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """规范化列名：去除首尾空白与 BOM 残留，避免 `timestamp ` / `\\ufefftimestamp`。"""
    out = df.copy()
    out.columns = [str(c).replace("\ufeff", "").strip() for c in out.columns]
    return out


# 常见中文列名 → 标准英文列名（真实导出 CSV 常为中文表头）
COLUMN_ALIASES = {
    "时间": "timestamp", "时刻": "timestamp", "时间戳": "timestamp",
    "风速": "wind_speed", "功率": "power_kw", "有功功率": "power_kw",
    "风机功率": "power_kw", "桨距角": "pitch_deg", "转速": "rotor_rpm",
    "环境温度": "ambient_temp", "状态": "status", "状态码": "status",
    "水平面辐照": "ghi", "总辐照": "ghi", "倾斜面辐照": "poa", "辐照": "poa",
    "组件温度": "module_temp", "直流功率": "dc_power_kw", "交流功率": "ac_power_kw",
    "逆变器状态": "inverter_status",
}


def apply_column_aliases(df: pd.DataFrame) -> pd.DataFrame:
    """把中文常见列名映射为标准英文列名；不冲突时才替换。"""
    out = df.copy()
    existing = set(out.columns)
    rename = {c: COLUMN_ALIASES[c] for c in out.columns
              if c in COLUMN_ALIASES and COLUMN_ALIASES[c] not in existing}
    return out.rename(columns=rename) if rename else out


def _sniff_sep(text: str) -> str:
    """在文首 4096 字符内按出现次数挑分隔符（逗号 / 分号 / 制表符）。"""
    counts = {s: text[:4096].count(s) for s in (",", ";", "\t")}
    best = max(counts.values())
    return max(counts, key=counts.get) if best > 0 else ","


def _read_csv_text(text: str, **kwargs) -> pd.DataFrame:
    """文本统一入口：按嗅探出的分隔符交给 pandas 解析。"""
    if "sep" not in kwargs and "delimiter" not in kwargs:
        kwargs["sep"] = _sniff_sep(text)
    return pd.read_csv(io.StringIO(text), **kwargs)


def read_csv_robust(source, **kwargs) -> pd.DataFrame:
    """健壮读取 CSV：自动处理编码、分隔符与列名噪声。

    真实场景常见脏数据：Excel 导出的 UTF-8 BOM、GBK 编码、分号/制表符分隔、
    列名带首尾空格。本函数统一兜底，读取后列名已规范化。
    `source` 可以是文件路径、字节串或类文件对象。

    注：文件路径也先读字节再解码并嗅探分隔符，与 bytes / 文件对象口径一致
    （此前路径分支直接 `pd.read_csv`，分号分隔的导出文件会被读成单列）。
    """
    if isinstance(source, (bytes, bytearray)):
        df = _read_csv_text(_decode_bytes(bytes(source)), **kwargs)
    elif hasattr(source, "read"):
        raw = source.read()
        if isinstance(raw, (bytes, bytearray)):
            df = _read_csv_text(_decode_bytes(bytes(raw)), **kwargs)
        else:
            df = _read_csv_text(str(raw), **kwargs)
    else:
        # 文件路径：先读字节，统一走编码兜底 + 分隔符嗅探
        with open(source, "rb") as fh:
            df = _read_csv_text(_decode_bytes(fh.read()), **kwargs)
    return apply_column_aliases(normalize_columns(df))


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
    n_raw = len(out)
    out = out.dropna(subset=[time_col]).sort_values(time_col)
    summary.n_invalid_time = n_raw - len(out)

    # 数值列统一转数值：字符串数字可比较；无法解析的脏值置 NaN 并计数（不再抛 TypeError）
    n_bad_num = 0
    for col in NUMERIC_COLS:
        if col not in out.columns:
            continue
        raw = out[col]
        if pd.api.types.is_numeric_dtype(raw):
            continue
        num = pd.to_numeric(raw, errors="coerce")
        n_bad_num += int((raw.notna() & num.isna()).sum())
        out[col] = num

    if drop_dup:
        before = len(out)
        out = out.drop_duplicates(subset=[time_col] + _id_cols(out), keep="first")
        summary.n_duplicates = before - len(out)

    if bounds:
        n_oob = 0
        for col, (lo, hi) in bounds.items():
            if col in out.columns:
                vals = pd.to_numeric(out[col], errors="coerce")
                bad = (vals < lo) | (vals > hi)
                n_oob += int(bad.sum())
                out.loc[bad, col] = np.nan
        summary.n_out_of_range = n_oob
    summary.n_invalid_numeric = n_bad_num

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


def fill_missing(df: pd.DataFrame, cols: list[str], method: str = "interpolate",
                 max_gap: int | None = 2) -> pd.DataFrame:
    """缺失处理：线性插值或前向填充（时间序列）。

    max_gap（仅 `method="interpolate"`）：只填**连续缺失长度 ≤ max_gap** 的内部缺口；
    更长的缺口保留 NaN（未知，不猜），尾部/首部缺口也不做外推。`max_gap=None` 恢复旧行为
    （全量插值 + 两端外推）。
    为什么：8760 h 年数据里一段 10 h 功率缺失，线性插值会在高风速段填出「连续下降的斜坡」
    → 理论功率曲线被这些假斜坡污染、且假功率与相邻真实功率错位 → 损失虚高、误报暴增（见 FORMULAS §6.2）。
    """
    out = df.copy()
    for c in cols:
        if c not in out.columns:
            continue
        if method == "interpolate":
            if max_gap is None:
                out[c] = out[c].interpolate(method="linear", limit_direction="both")
                continue
            s = pd.to_numeric(out[c], errors="coerce")
            na = s.isna()
            # 连续 NaN 游程长度（按相邻行分段，数据已按时间排序）
            run_len = na.groupby((na != na.shift()).cumsum()).transform("size")
            interp = s.interpolate(method="linear", limit_area="inside")
            fillable = na & (run_len <= max_gap) & interp.notna()
            out[c] = s.where(~fillable, interp)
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
