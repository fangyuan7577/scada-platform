"""看板输入校验与兜底（纯函数，不依赖 streamlit，便于离线测试）。

目标：在「空表、缺必需列、样本过少、时间跨度不足」时给出人类可读提示，
避免看板静默白屏或抛栈。UI 层只需读取返回的问题清单并渲染即可。
"""
from __future__ import annotations

import pandas as pd

from . import config as C
from . import io_utils as IO

# 少于该行数视为「样本过少」，结论仅供参考（按逐小时数据约 1 天）
MIN_ROWS_WARN = C.MIN_ROWS_WARN
# 时间跨度下限（天）：过短时季节/月度分析无意义
MIN_DAYS_WARN = C.MIN_DAYS_WARN


def check_analysis_inputs(df: pd.DataFrame, kind: str) -> list[str]:
    """返回问题清单（空列表表示通过）。

    仅做「能否可靠分析」的判定，不修改数据、不抛异常。
    """
    problems: list[str] = []
    if df is None or len(df) == 0:
        return ["数据为空：请上传有效 CSV 或点击「一键生成合成数据」。"]

    # 1) 必需列
    missing = IO.validate_schema(df, kind)
    if missing:
        problems.append(f"缺少必需列：{', '.join(missing)}。请检查表头（支持中文表头自动映射）。")
        # 缺必需列时后续行数/时间判断意义有限，直接返回
        return problems

    # 1b) 列名在但整列无有效数值（全 NaN / 全脏值 / 全越限）：阻断，避免「成功但全是 0」
    empty = IO.empty_required_cols(df, kind)
    if empty:
        problems.append(f"必需列无有效数值（整列为空或全 NaN）：{', '.join(empty)}，无法分析。")
        return problems

    # 2) 行数过少
    if len(df) < MIN_ROWS_WARN:
        problems.append(f"样本过少（{len(df)} 行 < {MIN_ROWS_WARN}）：结论仅供参考，建议提供更长时间序列。")

    # 3) 时间跨度（仅在存在 timestamp 列时判断）
    if "timestamp" in df.columns:
        try:
            ts = pd.to_datetime(df["timestamp"], errors="coerce", format="mixed").dropna()
        except (ValueError, TypeError):
            ts = pd.to_datetime(df["timestamp"], errors="coerce").dropna()
        if ts.empty:
            problems.append("时间列无有效值：无法做时序统计，请检查 timestamp 格式。")
        else:
            span_days = (ts.max() - ts.min()).total_seconds() / 86400.0
            if span_days < MIN_DAYS_WARN:
                problems.append(f"时间跨度不足（约 {span_days:.1f} 天 < {MIN_DAYS_WARN} 天）："
                                "月度/季节分析无意义，结论仅供参考。")
    return problems


def is_usable(df: pd.DataFrame, kind: str) -> bool:
    """是否可进入分析：无「阻断级」问题（仅样本过少为提示，不算阻断）。"""
    problems = check_analysis_inputs(df, kind)
    blocking = [p for p in problems if "样本过少" not in p and "时间跨度不足" not in p]
    return len(blocking) == 0
