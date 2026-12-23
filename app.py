"""新能源场站 SCADA 性能评估与异常诊断平台 — Streamlit 看板。

启动：
    streamlit run app.py

页签渲染逻辑在 src/ui_tabs.py；本文件只保留数据读取缓存、侧栏与主流程编排。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config as C
from src import synth_data as SD
from src import io_utils as IO
from src import pipeline as PL
from src import ui_guard as UG
from src import ui_tabs as UT

st.set_page_config(page_title="新能源 SCADA 性能评估平台", page_icon="⚡", layout="wide")

DISCLAIMER = UT.DISCLAIMER


# ----------------------------------------------------------------------
# 缓存数据读取
# ----------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_csv_bytes(raw: bytes, kind: str) -> pd.DataFrame:
    df = IO.read_csv_robust(raw)
    missing = IO.validate_schema(df, kind)
    if missing:
        raise ValueError(f"缺少必需列：{', '.join(missing)}")
    bounds = IO.WIND_BOUNDS if kind == "wind" else IO.PV_BOUNDS
    clean, _ = IO.clean_frame(df, bounds=bounds)
    return clean


@st.cache_data(show_spinner=False)
def gen_synth(kind: str) -> pd.DataFrame:
    if kind == "wind":
        return SD.generate_wind_dataframe()
    return SD.generate_pv_dataframe()


@st.cache_data(show_spinner=False)
def run_analysis(df: pd.DataFrame, kind: str, price: float) -> dict:
    if kind == "wind":
        return PL.run_wind_pipeline(df, price=price)
    return PL.run_pv_pipeline(df, price=price)


# ----------------------------------------------------------------------
# 侧边栏
# ----------------------------------------------------------------------
def sidebar():
    st.sidebar.title("⚡ SCADA 评估平台")
    st.sidebar.caption(DISCLAIMER)
    kind_cn = st.sidebar.radio("场站类型", ["风电", "光伏"], horizontal=True)
    kind = "wind" if kind_cn == "风电" else "pv"

    st.sidebar.markdown("### 数据接入")
    uploaded = st.sidebar.file_uploader(f"上传{kind_cn} CSV", type=["csv"])
    use_synth = st.sidebar.button("🧪 一键生成合成数据", use_container_width=True)

    price = st.sidebar.number_input("上网电价 (元/kWh)", min_value=0.0, max_value=2.0,
                                    value=float(C.DEFAULT_PRICE), step=0.01, format="%.4f")
    run = st.sidebar.button("🚀 运行分析", type="primary", use_container_width=True)

    df = None
    source = None
    if uploaded is not None:
        try:
            df = load_csv_bytes(uploaded.getvalue(), kind)
            source = f"上传文件：{uploaded.name}"
        except Exception as exc:  # 解析/校验失败给出明确提示，而不是静默出空表
            st.sidebar.error(f"上传文件无法解析：{exc}")
            df = None
    elif use_synth or st.session_state.get(f"synth_{kind}_loaded"):
        df = gen_synth(kind)
        st.session_state[f"synth_{kind}_loaded"] = True
        source = "内置合成数据"

    st.sidebar.markdown("---")
    st.sidebar.caption("字段要求见 README；true_label 仅用于评估。")
    return kind, kind_cn, df, price, run, source


# ----------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------
def main():
    kind, kind_cn, df, price, run, source = sidebar()
    st.title("⚡ 新能源场站 SCADA 性能评估与异常诊断平台")
    st.caption(f"{DISCLAIMER}  ｜ 当前场站：{kind_cn}")

    if df is None:
        st.info("请在左侧上传 CSV，或点击「🧪 一键生成合成数据」快速体验。")
        st.markdown("""
        **快速开始**
        1. 侧边栏选择场站类型（风电 / 光伏）
        2. 点击「一键生成合成数据」
        3. 点击「运行分析」
        """)
        return

    # 输入校验：阻断级问题（空表/缺列/无有效时间）直接提示并不进入分析
    problems = UG.check_analysis_inputs(df, kind)
    if not UG.is_usable(df, kind):
        for msg in problems:
            st.error(msg)
        st.info("已停止分析：请修正数据后重试，或使用「一键生成合成数据」。")
        st.dataframe(df.head(20), use_container_width=True)
        return
    # 非阻断提示（样本过少 / 时间跨度不足）：提示但仍允许分析
    for msg in problems:
        st.warning(msg)

    if not run and not st.session_state.get(f"analyzed_{kind}"):
        st.warning("数据已加载，点击侧边栏「🚀 运行分析」开始。")
        st.dataframe(df.head(20), use_container_width=True)
        return

    st.session_state[f"analyzed_{kind}"] = True
    try:
        with st.spinner("正在分析…"):
            row = run_analysis(df, kind, price)
    except Exception as exc:  # 分析异常不整页崩溃，给出原因并可展开细节
        st.error(f"分析失败：{type(exc).__name__}: {exc}")
        with st.expander("查看详细异常栈（排查用）"):
            st.exception(exc)
        st.info("请检查数据格式，或返回「一键生成合成数据」使用标准样例。")
        return
    st.success(f"分析完成（数据来源：{source}）")

    tabs = st.tabs(["📊 数据概览", "🌬 风电评估" if kind == "wind" else "☀ 光伏评估",
                    "🔎 异常诊断", "💰 损失与经济", "📄 报告导出"])
    with tabs[0]:
        UT.tab_overview(row)
    with tabs[1]:
        UT.tab_wind(row) if kind == "wind" else UT.tab_pv(row)
    with tabs[2]:
        UT.tab_anomaly(row)
    with tabs[3]:
        UT.tab_loss(row)
    with tabs[4]:
        UT.tab_report(row, kind)


if __name__ == "__main__":
    main()
