"""看板页签渲染与共享 UI 辅助（从 app.py 抽出，控制主文件行数）。

本模块只依赖 streamlit / plotly / pandas / numpy 与 src 内的纯逻辑模块，
不含任何数据读取或分析编排，便于 app.py 保持精简。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import wind_model as WM
from src import metrics as M
from src import anomaly as AN
from src import report as RP

DISCLAIMER = "合成数据演示 / 售前估算口径，不构成运行考核依据。"


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def kpi_row(items):
    """渲染一行 KPI 指标卡。items: [(label, value), ...]。"""
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value)


# ----------------------------------------------------------------------
# Tab1 数据概览
# ----------------------------------------------------------------------
def tab_overview(row: dict):
    st.subheader("数据概览")
    # 诊断降级提示：缺可选诊断列时对应判据已跳过（检测能力下降，流程不中断）
    degraded = row.get("degraded") or []
    if degraded:
        st.warning(f"诊断降级：数据缺少可选列 {', '.join(degraded)}，依赖这些列的判据已跳过"
                   "（检测能力下降，结论仅供参考）。")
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
    # 质量报告下载
    qframe = RP.quality_csv_frame(q)
    if not qframe.empty:
        st.download_button("⬇ 下载数据质量报告 CSV", to_csv_bytes(qframe),
                           file_name=f"quality_{row.get('kind', 'data')}.csv", mime="text/csv")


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
    # 分箱质量（覆盖率 / 低样本箱），提示功率曲线的样本支撑程度
    kpi_row([("分箱覆盖率", f"{s.get('分箱覆盖率', 0):.0%}"),
             ("低样本箱数", s.get("低样本箱数", 0)),
             ("空箱数", s.get("空箱数", 0)),
             ("Weibull k", s.get("Weibull_k", "-")),
             ("Weibull c", s.get("Weibull_c", "-"))])
    kpi_row([("理论容量因子", f"{s.get('理论容量因子', 0):.4f}"),
             ("容量因子差距", f"{s.get('容量因子差距', 0):.4f}")])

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
             ("逆变器效率", s.get("逆变器效率均值") if s.get("逆变器效率均值") is not None else "不可得（缺 dc_power_kw）"),
             ("总发电量 (MWh)", round(s.get("总发电量_kWh", 0) / 1000, 1))])
    # 温度系数灵敏度（±0.001 /℃ 三档对期望 PR 的影响）
    sens = row.get("pr_sensitivity")
    if sens is not None:
        if sens.get("available"):
            kpi_row([("PR 温度灵敏度 (±0.001/℃)", f"{sens.get('spread_pp', 0):.2f} 百分点"),
                     ("期望PR(γ=-0.004)", f"{sens.get('gamma_-0.004', 0):.4f}")])
        else:
            st.info("PR 温度灵敏度不可得：缺少 module_temp / poa 或白天有效样本不足，未计算（不代表灵敏度为 0）。")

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

    # 低 PR 日诊断与归因
    st.markdown("**低 PR 日诊断（日 PR < 0.7）**")
    diag = row.get("low_pr_diag")
    if diag is not None and not diag.empty:
        vc = diag["cause"].value_counts().reset_index()
        vc.columns = ["归因", "天数"]
        c1, c2 = st.columns([1, 2])
        with c1:
            st.dataframe(vc, use_container_width=True, hide_index=True)
        with c2:
            st.dataframe(diag, use_container_width=True, hide_index=True)
    else:
        st.success("无低 PR 日（日 PR 均 ≥ 0.7）")


# ----------------------------------------------------------------------
# Tab4 异常诊断
# ----------------------------------------------------------------------
def tab_anomaly(row: dict):
    st.subheader("异常诊断")
    # 诊断降级可见：缺可选诊断列 → 对应判据已跳过，避免把降级结果当完整诊断
    degraded = row.get("degraded") or []
    if degraded:
        st.warning(f"诊断降级：缺少可选列 {', '.join(degraded)}，依赖这些列的判据已跳过，检测能力下降（结论仅供参考）。")
    df = row["df"]
    metrics = row["metrics"]
    b = metrics["binary"]
    mc = metrics["multiclass"]
    eval_ok = row.get("eval_available", bool(b))
    if eval_ok:
        kpi_row([("二分类 Precision", f"{b.get('precision',0):.3f}"), ("二分类 Recall", f"{b.get('recall',0):.3f}"),
                 ("二分类 F1", f"{b.get('f1',0):.3f}"), ("多分类 Macro-F1", f"{mc.get('macro_f1',0):.3f}")])
    else:
        # 无 true_label：离线评估不可得，不能把「没算」显示成 0.000
        kpi_row([("二分类 Precision", "不可得"), ("二分类 Recall", "不可得"),
                 ("二分类 F1", "不可得"), ("多分类 Macro-F1", "不可得")])
        st.info("缺少 true_label：离线评估指标不可得（上传真实数据通常没有真值标签）；预测结果与损失仍可用于运行诊断。")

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

    # 误报/漏报诊断（真值仅离线评估用）
    st.markdown("**误报 / 漏报诊断（TP/FP/FN，真值仅离线评估用）**")
    attr = row.get("attribution") or {}
    aframe = AN.attribution_frame(attr)
    if not aframe.empty:
        st.dataframe(aframe, use_container_width=True, hide_index=True)
    else:
        st.info("无真值标签，跳过误报/漏报诊断（上传真实数据通常无 true_label）。")

    st.markdown("**异常分数时间线**")
    step = max(1, len(df) // 3000)
    sub = df.iloc[::step]
    fig = px.scatter(sub, x="timestamp", y="anomaly_score", color="pred_label",
                     color_discrete_sequence=px.colors.qualitative.Bold)
    fig.update_layout(xaxis_title="时间", yaxis_title="异常分数", height=340,
                      margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

    # 异常按类别×月汇总 + 清单下载
    st.markdown("**异常按类别×月汇总**")
    monthly = M.anomaly_by_month(df)
    if not monthly.empty:
        st.dataframe(monthly, use_container_width=True, hide_index=True)
    # 异常清单下载（pred_label != normal）
    anomaly_df = df[df["pred_label"] != "normal"] if "pred_label" in df.columns else df
    st.download_button("⬇ 下载异常清单 CSV", to_csv_bytes(anomaly_df),
                       file_name=f"anomaly_{row.get('kind', 'data')}.csv", mime="text/csv")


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
    # 未知损失行（实测缺失/长缺口）：损失不可得，总额只含可计算行
    unknown = int(ls.get("未知损失行数", 0) or 0)
    if unknown:
        st.warning(f"有 {unknown} 条记录实测电量缺失（长缺口未插值），其损失不可得、未计入损失合计"
                   "（损失率分母也只取损失可计算的行）。")

    # 可恢复损失（欠性能+漂移，内部可修复）
    rec = row.get("recoverable") or {}
    if rec:
        kpi_row([("可恢复损失电量 (MWh)", round(rec.get("recoverable_kwh", 0) / 1000, 2)),
                 ("可恢复损失金额 (元)", f"{rec.get('recoverable_yuan', 0):,.0f}"),
                 ("限电损失 (MWh)", round(rec.get("curtailment_kwh", 0) / 1000, 2)),
                 ("欠性能损失 (MWh)", round(rec.get("underperform_kwh", 0) / 1000, 2))])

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
def _wind_quality(row: dict, kind: str) -> dict | None:
    """风电返回风机质量/风资源摘要（Weibull k/c、分箱覆盖率）；光伏返回 None。"""
    if kind != "wind":
        return None
    s = row.get("eval", {}).get("summary", {})
    keys = ["Weibull_k", "Weibull_c", "分箱覆盖率", "低样本箱数", "空箱数"]
    return {k: s.get(k) for k in keys if k in s}


def tab_report(row: dict, kind: str):
    st.subheader("报告导出")
    st.caption(DISCLAIMER)
    metrics = row["metrics"]
    ls = row["loss_summary"]

    summary_df = pd.DataFrame([{"指标": k, "值": v} for k, v in {**row["kpis"], **ls}.items()])
    anomaly_df = row["loss_df"]
    if "pred_label" in anomaly_df.columns:
        anomaly_df = anomaly_df[anomaly_df["pred_label"] != "normal"]

    quality_df = RP.quality_csv_frame(row.get("quality"))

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
            Path("reports") / f"_tmp_{kind}.html",
            inputs=RP.ReportInputs(
                kpis=row["kpis"], metrics=metrics, loss_summary=ls,
                anomaly_by_cat=row["loss_by_cat"], low_pr=row.get("low_pr_diag"),
                data_quality=row.get("quality"), quality=_wind_quality(row, kind),
                recoverable=row.get("recoverable"),
                attribution_frame=AN.attribution_frame(row.get("attribution") or {}),
                kind=kind, degraded=row.get("degraded")))
        st.download_button("⬇ HTML 简报", html.read_bytes(),
                           file_name=f"report_{kind}.html", mime="text/html",
                           use_container_width=True)
    if not quality_df.empty:
        st.download_button("⬇ 数据质量报告 CSV", to_csv_bytes(quality_df),
                           file_name=f"quality_{kind}.csv", mime="text/csv")

    st.markdown("**汇总预览**")
    st.dataframe(summary_df, use_container_width=True, hide_index=True)
    st.markdown("**异常清单预览（前 20 条）**")
    st.dataframe(anomaly_df.head(20), use_container_width=True, hide_index=True)
