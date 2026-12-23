"""新能源场站 SCADA 性能评估与异常诊断平台 — Streamlit 看板。

启动：
    streamlit run app.py
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import config as C
from src import synth_data as SD
from src import io_utils as IO
from src import wind_model as WM
from src import metrics as M
from src import report as RP
from src import pipeline as PL

st.set_page_config(page_title="新能源 SCADA 性能评估平台", page_icon="⚡", layout="wide")

DISCLAIMER = "合成数据演示 / 售前估算口径，不构成运行考核依据。"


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


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def kpi_row(items):
    """渲染一行 KPI 指标卡。items: [(label, value), ...]。"""
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value)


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
# Tab1 数据概览
# ----------------------------------------------------------------------
def tab_overview(row: dict):
    st.subheader("数据概览")
    df = row["df"]
    q = row["quality"]
    miss = np.mean(list(q.missing_rate.values())) if q.missing_rate else 0.0
    kpi_row([("记录数", f"{len(df):,}"), ("起始时间", q.time_start[:16] if q.time_start else "-"),
             ("结束时间", q.time_end[:16] if q.time_end else "-"), ("平均缺失率", f"{miss:.2%}")])

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**各字段缺失率**")
        miss_df = pd.DataFrame({"字段": list(q.missing_rate.keys()),
                                "缺失率": list(q.missing_rate.values())})
        st.dataframe(miss_df, use_container_width=True, hide_index=True)
    with col2:
        st.markdown("**状态码分布**")
        if q.status_counts:
            sc = pd.DataFrame({"状态码": list(q.status_counts.keys()),
                              "计数": list(q.status_counts.values())})
            st.plotly_chart(px.bar(sc, x="状态码", y="计数", text="计数"),
                            use_container_width=True)
        else:
            st.info("无状态字段")
    st.markdown("**数据质量摘要**")
    st.json(q.as_dict())


# ----------------------------------------------------------------------
# Tab2 风电评估
# ----------------------------------------------------------------------
def tab_wind(row: dict):
    st.subheader("风电性能评估")
    df = row["df"]
    ev = row["eval"]
    s = ev["summary"]
    kpi_row([("容量因子", s.get("容量因子")), ("等效满发小时", s.get("等效满发小时")),
             ("功率曲线 R²", s.get("功率曲线R2")),
             ("总发电量 (MWh)", round(s.get("总发电量_kWh", 0) / 1000, 1))])

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**风速-功率散点 + 分箱均值**")
        curve = ev["curve"]
        fig = go.Figure()
        step = max(1, len(df) // 4000)
        sub = df.iloc[::step]
        fig.add_trace(go.Scattergl(x=sub["wind_speed"], y=sub["power_kw"], mode="markers",
                                   marker=dict(size=3, opacity=0.35, color="#60a5fa"),
                                   name="实测"))
        if not curve.empty:
            fig.add_trace(go.Scatter(x=curve["bin_center"], y=curve["theoretical_kw"],
                                     mode="lines+markers", line=dict(color="#ef4444", width=2),
                                     name="理论曲线"))
        fig.update_layout(xaxis_title="风速 (m/s)", yaxis_title="功率 (kW)", height=380,
                          margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("**分箱功率曲线（含标准差带）**")
        table = ev["bin_table"]
        if not table.empty:
            fig2 = go.Figure()
            upper = table["power_mean"] + table["power_std"].fillna(0)
            lower = (table["power_mean"] - table["power_std"].fillna(0)).clip(lower=0)
            fig2.add_trace(go.Scatter(x=table["bin_center"], y=upper, line=dict(width=0),
                                      showlegend=False, hoverinfo="skip"))
            fig2.add_trace(go.Scatter(x=table["bin_center"], y=lower, line=dict(width=0),
                                      fill="tonexty", fillcolor="rgba(96,165,250,0.2)",
                                      showlegend=False, hoverinfo="skip"))
            fig2.add_trace(go.Scatter(x=table["bin_center"], y=table["power_median"],
                                      mode="lines+markers", name="中位功率",
                                      line=dict(color="#2563eb", width=2)))
            fig2.update_layout(xaxis_title="风速箱中心 (m/s)", yaxis_title="功率 (kW)",
                               height=380, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig2, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.markdown("**残差分布**")
        resid = ev["residuals"]
        resid = resid[np.isfinite(resid)]
        if resid.size:
            fig3 = px.histogram(x=resid, nbins=60, color_discrete_sequence=["#34d399"])
            fig3.update_layout(xaxis_title="残差 (kW)", yaxis_title="计数", height=320,
                               margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig3, use_container_width=True)
        dev = WM.deviation_summary(ev["residuals"])
        st.caption(f"残差均值 {dev.get('residual_mean',0):.1f} kW；P5 {dev.get('residual_p05',0):.1f} kW")
    with col4:
        st.markdown("**月度发电量**")
        tmp = df.copy()
        tmp["month"] = pd.to_datetime(tmp["timestamp"]).dt.to_period("M").astype(str)
        mon = tmp.groupby("month")["power_kw"].sum().reset_index()
        fig4 = px.bar(mon, x="month", y="power_kw", color_discrete_sequence=["#f59e0b"])
        fig4.update_layout(xaxis_title="月份", yaxis_title="发电量 (kWh)", height=320,
                           margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig4, use_container_width=True)


# ----------------------------------------------------------------------
# Tab3 光伏评估
# ----------------------------------------------------------------------
def tab_pv(row: dict):
    st.subheader("光伏性能评估")
    ev = row["eval"]
    s = ev["summary"]
    kpi_row([("系统 PR", s.get("系统PR")), ("PR 中位数", s.get("PR中位数")),
             ("逆变器效率", s.get("逆变器效率均值")),
             ("总发电量 (MWh)", round(s.get("总发电量_kWh", 0) / 1000, 1))])

    work = ev["work"]
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**理论 vs 实际发电量（按月）**")
        mon = ev["monthly_pr"]
        fig = go.Figure()
        fig.add_trace(go.Bar(x=mon["month"], y=mon["ac_kwh"], name="实际", marker_color="#3b82f6"))
        fig.add_trace(go.Scatter(x=mon["month"], y=mon["ref_kwh"], name="参考(辐照×容量)",
                                 mode="lines+markers", line=dict(color="#ef4444")))
        fig.update_layout(xaxis_title="月份", yaxis_title="电量 (kWh)", height=360,
                          margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("**月度 PR**")
        mon = ev["monthly_pr"]
        fig2 = px.bar(mon, x="month", y="pr", color_discrete_sequence=["#10b981"])
        fig2.add_hline(y=0.8, line_dash="dash", line_color="#9ca3af", annotation_text="参考 0.8")
        fig2.update_layout(xaxis_title="月份", yaxis_title="PR", height=360,
                           margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown("**PR 时间序列（白天）**")
    day = work[work["ref_kwh"] > 1e-6].copy()
    step = max(1, len(day) // 3000)
    day = day.iloc[::step]
    fig3 = px.line(day, x="timestamp", y="pr", color_discrete_sequence=["#8b5cf6"])
    fig3.update_layout(xaxis_title="时间", yaxis_title="PR", height=320,
                       margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig3, use_container_width=True)


# ----------------------------------------------------------------------
# Tab4 异常诊断
# ----------------------------------------------------------------------
def tab_anomaly(row: dict):
    st.subheader("异常诊断")
    df = row["df"]
    metrics = row["metrics"]
    b = metrics["binary"]
    mc = metrics["multiclass"]
    kpi_row([("二分类 Precision", f"{b.get('precision',0):.3f}"), ("二分类 Recall", f"{b.get('recall',0):.3f}"),
             ("二分类 F1", f"{b.get('f1',0):.3f}"), ("多分类 Macro-F1", f"{mc.get('macro_f1',0):.3f}")])

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**预测标签分布**")
        vc = df["pred_label"].value_counts().reset_index()
        vc.columns = ["预测标签", "计数"]
        st.plotly_chart(px.pie(vc, names="预测标签", values="计数", hole=0.4),
                        use_container_width=True)
    with col2:
        st.markdown("**真实 vs 预测 混淆矩阵**")
        cm = metrics["confusion"]
        if isinstance(cm, pd.DataFrame) and not cm.empty:
            fig = px.imshow(cm, text_auto=True, aspect="auto",
                            color_continuous_scale="Blues")
            fig.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig, use_container_width=True)

    st.markdown("**各类别召回率**")
    pr = mc.get("per_class_recall", {})
    st.dataframe(pd.DataFrame([{"类别": k, "召回率": v} for k, v in pr.items()]),
                 use_container_width=True, hide_index=True)

    st.markdown("**异常分数时间线**")
    step = max(1, len(df) // 3000)
    sub = df.iloc[::step]
    fig = px.scatter(sub, x="timestamp", y="anomaly_score", color="pred_label",
                     color_discrete_sequence=px.colors.qualitative.Bold)
    fig.update_layout(xaxis_title="时间", yaxis_title="异常分数", height=340,
                      margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)


# ----------------------------------------------------------------------
# Tab5 损失与经济
# ----------------------------------------------------------------------
def tab_loss(row: dict):
    st.subheader("损失与经济")
    ls = row["loss_summary"]
    kpi_row([("总损失电量 (MWh)", round(ls.get("总损失电量_kWh", 0) / 1000, 2)),
             ("总损失金额 (元)", f"{ls.get('总损失金额_元',0):,.0f}"),
             ("理论发电量 (MWh)", round(ls.get("理论发电量_kWh", 0) / 1000, 2)),
             ("损失率", f"{ls.get('损失率',0):.2%}")])

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**按异常类型损失电量**")
        cat = row["loss_by_cat"]
        if not cat.empty:
            fig = px.bar(cat, x="loss_category", y="loss_kwh", color="loss_category",
                         text_auto=".0f")
            fig.update_layout(showlegend=False, xaxis_title="异常类型", yaxis_title="损失电量 (kWh)",
                              height=340, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig, use_container_width=True)
    with col2:
        st.markdown("**按异常类型损失金额**")
        if not cat.empty:
            fig2 = px.bar(cat, x="loss_category", y="loss_yuan", color="loss_category",
                          text_auto=".0f")
            fig2.update_layout(showlegend=False, xaxis_title="异常类型", yaxis_title="损失金额 (元)",
                               height=340, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig2, use_container_width=True)

    st.markdown("**月度损失趋势**")
    mon = row["loss_by_month"]
    if not mon.empty:
        fig3 = go.Figure()
        fig3.add_trace(go.Bar(x=mon["period"], y=mon["loss_kwh"], name="损失电量 (kWh)",
                              marker_color="#f87171"))
        fig3.update_layout(xaxis_title="月份", yaxis_title="损失电量 (kWh)", height=300,
                           margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig3, use_container_width=True)

    st.markdown("**异常损失明细（前 30 条）**")
    detail = row["loss_df"]
    detail = detail[detail["loss_kwh"] > 0].sort_values("loss_kwh", ascending=False)
    show_cols = [c for c in ["timestamp", "loss_category", "theoretical_kwh", "loss_kwh", "loss_yuan"]
                 if c in detail.columns]
    st.dataframe(detail[show_cols].head(30), use_container_width=True, hide_index=True)

    st.markdown("**月度损失报表**")
    mreport = row.get("monthly_report")
    if mreport is not None and not mreport.empty:
        st.dataframe(mreport, use_container_width=True, hide_index=True)
        st.download_button("⬇ 下载月度损失报表 CSV", to_csv_bytes(mreport),
                           file_name=f"monthly_loss_{row['kind']}.csv", mime="text/csv")
    else:
        st.info("暂无月度损失数据")


# ----------------------------------------------------------------------
# Tab6 报告导出
# ----------------------------------------------------------------------
def tab_report(row: dict, kind: str):
    st.subheader("报告导出")
    st.caption(DISCLAIMER)
    metrics = row["metrics"]
    ls = row["loss_summary"]

    summary_df = pd.DataFrame([{"指标": k, "值": v} for k, v in {**row["kpis"], **ls}.items()])
    anomaly_df = row["loss_df"]
    if "pred_label" in anomaly_df.columns:
        anomaly_df = anomaly_df[anomaly_df["pred_label"] != "normal"]

    c1, c2, c3 = st.columns(3)
    with c1:
        st.download_button("⬇ 汇总 CSV", to_csv_bytes(summary_df),
                           file_name=f"summary_{kind}.csv", mime="text/csv",
                           use_container_width=True)
    with c2:
        st.download_button("⬇ 异常清单 CSV", to_csv_bytes(anomaly_df),
                           file_name=f"anomaly_{kind}.csv", mime="text/csv",
                           use_container_width=True)
    with c3:
        html = RP.export_html_report(
            Path("reports") / f"_tmp_{kind}.html", kpis=row["kpis"], metrics=metrics,
            loss_summary=ls, anomaly_by_cat=row["loss_by_cat"], kind=kind)
        st.download_button("⬇ HTML 简报", html.read_bytes(),
                           file_name=f"report_{kind}.html", mime="text/html",
                           use_container_width=True)

    st.markdown("**汇总预览**")
    st.dataframe(summary_df, use_container_width=True, hide_index=True)
    st.markdown("**异常清单预览（前 20 条）**")
    st.dataframe(anomaly_df.head(20), use_container_width=True, hide_index=True)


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

    if not run and not st.session_state.get(f"analyzed_{kind}"):
        st.warning("数据已加载，点击侧边栏「🚀 运行分析」开始。")
        st.dataframe(df.head(20), use_container_width=True)
        return

    st.session_state[f"analyzed_{kind}"] = True
    with st.spinner("正在分析…"):
        row = run_analysis(df, kind, price)
    st.success(f"分析完成（数据来源：{source}）")

    tabs = st.tabs(["📊 数据概览", "🌬 风电评估" if kind == "wind" else "☀ 光伏评估",
                    "🔎 异常诊断", "💰 损失与经济", "📄 报告导出"])
    with tabs[0]:
        tab_overview(row)
    with tabs[1]:
        if kind == "wind":
            tab_wind(row)
        else:
            tab_pv(row)
    with tabs[2]:
        tab_anomaly(row)
    with tabs[3]:
        tab_loss(row)
    with tabs[4]:
        tab_report(row, kind)


if __name__ == "__main__":
    main()
