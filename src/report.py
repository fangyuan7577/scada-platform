"""报告导出：汇总 CSV、异常清单 CSV、HTML 简报。

HTML 简报含 KPI、图表摘要（内嵌 Plotly）、免责声明。
顶部固定注明：合成数据演示 / 售前估算口径，不构成运行考核依据。
"""
from __future__ import annotations

import html
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import config as C
from .loss_econ import aggregate_by_category, monthly_loss_report

DISCLAIMER = "合成数据演示 / 售前估算口径，不构成运行考核依据。"

QUALITY_COLUMNS = ["指标", "值"]


def quality_csv_frame(quality) -> pd.DataFrame:
    """把 QualitySummary（或 as_dict() 结果）规整为两列质量报告表。

    列：指标 / 值。缺失率展开为「缺失率:字段名」独立行，便于 CSV 阅读。
    """
    if quality is None:
        return pd.DataFrame(columns=QUALITY_COLUMNS)
    d = quality.as_dict() if hasattr(quality, "as_dict") else dict(quality)
    rows = [
        {"指标": "记录数", "值": d.get("记录数")},
        {"指标": "起始时间", "值": d.get("起始时间")},
        {"指标": "结束时间", "值": d.get("结束时间")},
        {"指标": "重复行", "值": d.get("重复行")},
        {"指标": "越限置NaN数", "值": d.get("越限置NaN数")},
        {"指标": "时间无效行", "值": d.get("时间无效行")},
        {"指标": "数值无效置NaN数", "值": d.get("数值无效置NaN数")},
    ]
    miss = d.get("缺失率") or {}
    for k, v in miss.items():
        rows.append({"指标": f"缺失率:{k}", "值": v})
    status = d.get("状态计数") or {}
    if status:
        for k, v in status.items():
            rows.append({"指标": f"状态计数:{k}", "值": v})
    else:
        rows.append({"指标": "状态计数", "值": "无状态字段"})
    return pd.DataFrame(rows, columns=QUALITY_COLUMNS)


def export_quality(df: pd.DataFrame, quality, path) -> Path:
    """导出数据质量报告 CSV（两列：指标/值）。"""
    p = Path(path)
    ensure_dir(p.parent)
    frame = quality_csv_frame(quality)
    # 附带数据行数（来自 df）以便核对
    if df is not None:
        frame = pd.concat([frame, pd.DataFrame([{"指标": "数据行数(df)", "值": len(df)}])],
                          ignore_index=True)
    frame.to_csv(p, index=False, encoding="utf-8-sig")
    return p


def quality_html(quality) -> str:
    """生成数据质量 HTML 片段（缺失率表 + 概览指标）；无数据给占位。"""
    frame = quality_csv_frame(quality)
    if frame.empty:
        return "<p>（无数据质量信息）</p>"
    return _table_html(frame, max_rows=60)



def ensure_dir(path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def export_summary_csv(summary: dict, path) -> Path:
    """导出汇总 KPI 为 CSV（两列 key/value）。"""
    p = Path(path)
    ensure_dir(p.parent)
    rows = [{"指标": k, "值": v} for k, v in summary.items()]
    pd.DataFrame(rows).to_csv(p, index=False, encoding="utf-8-sig")
    return p


def _export_df_csv(df: pd.DataFrame, path) -> Path:
    """通用 DataFrame 导出为 UTF-8-SIG CSV（无需索引）。"""
    p = Path(path)
    ensure_dir(p.parent)
    df.to_csv(p, index=False, encoding="utf-8-sig")
    return p


def export_anomaly_csv(df: pd.DataFrame, path, cols: list[str] | None = None) -> Path:
    """导出异常清单 CSV，只保留 pred_label != normal 的行。"""
    p = Path(path)
    ensure_dir(p.parent)
    if df is None or df.empty:
        pd.DataFrame().to_csv(p, index=False, encoding="utf-8-sig")
        return p
    work = df
    if "pred_label" in work.columns:
        work = work[work["pred_label"] != "normal"]
    if cols:
        keep = [c for c in cols if c in work.columns]
        work = work[keep]
    work.to_csv(p, index=False, encoding="utf-8-sig")
    return p


def _kpi_html(kpis: dict) -> str:
    items = "".join(
        f'<div class="kpi"><div class="kpi-label">{html.escape(str(k))}</div>'
        f'<div class="kpi-value">{html.escape("不可得" if v is None else str(v))}</div></div>'
        for k, v in kpis.items()
    )
    return f'<div class="kpi-grid">{items}</div>'


def _table_html(df: pd.DataFrame, max_rows: int = 20) -> str:
    if df is None or df.empty:
        return "<p>无数据</p>"
    return df.head(max_rows).to_html(index=False, border=0, classes="tbl")


@dataclass
class ReportInputs:
    """报告输入参数打包（收敛 export_html_report/export_all 的众多可选参数）。

    字段与原关键字参数一一对应；旧 kwargs 调用方式仍兼容（内部转本 dataclass）。
    """
    kpis: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    loss_summary: dict = field(default_factory=dict)
    anomaly_by_cat: pd.DataFrame | None = None
    monthly_loss: pd.DataFrame | None = None
    low_pr: pd.DataFrame | None = None
    quality: dict | None = None
    data_quality: object | None = None
    recoverable: dict | None = None
    attribution_frame: pd.DataFrame | None = None
    chart_html: str | None = None
    kind: str = "wind"
    degraded: list | None = None


def _to_inputs(inputs: ReportInputs | None, kwargs: dict) -> ReportInputs:
    """把（可选的）dataclass 与旧式 kwargs 合并为 ReportInputs。"""
    if inputs is not None:
        return inputs
    valid = {f for f in ReportInputs.__dataclass_fields__.keys()}
    return ReportInputs(**{k: v for k, v in kwargs.items() if k in valid and v is not None})


def export_html_report(path, *, inputs: ReportInputs | None = None,
                       title: str = "新能源场站 SCADA 性能评估简报",
                       **kwargs) -> Path:
    """生成 HTML 简报。

    推荐用法：`export_html_report(path, inputs=ReportInputs(...))`。
    兼容旧式：`export_html_report(path, kpis=..., metrics=..., ...)`（内部转 dataclass）。
    """
    if inputs is None:
        inputs = _to_inputs(None, kwargs)
    kpis, metrics, loss_summary = inputs.kpis, inputs.metrics, inputs.loss_summary
    anomaly_by_cat, monthly_loss, low_pr = inputs.anomaly_by_cat, inputs.monthly_loss, inputs.low_pr
    quality, data_quality, recoverable = inputs.quality, inputs.data_quality, inputs.recoverable
    chart_html, kind = inputs.chart_html, inputs.kind
    attr_html = _table_html(inputs.attribution_frame, max_rows=10) if inputs.attribution_frame is not None \
        else "<p>（无真值，跳过误报/漏报诊断）</p>"
    p = Path(path)
    ensure_dir(p.parent)
    binary = metrics.get("binary", {}) if metrics else {}
    multi = metrics.get("multiclass", {}) if metrics else {}
    per_recall = multi.get("per_class_recall", {}) if multi else {}

    # 无 true_label 时离线评估不可得：显示「不可得」，不能把没算的指标写成 0.0000
    if binary:
        metric_html = (
            f'<div class="metric">二分类 Precision：{binary.get("precision", 0):.4f}</div>'
            f'<div class="metric">二分类 Recall：{binary.get("recall", 0):.4f}</div>'
            f'<div class="metric">二分类 F1：{binary.get("f1", 0):.4f}</div>'
            f'<div class="metric">多分类 Macro-F1：{multi.get("macro_f1", 0):.4f}</div>'
        )
    else:
        metric_html = (
            '<div class="metric">二分类 Precision：不可得</div>'
            '<div class="metric">二分类 Recall：不可得</div>'
            '<div class="metric">二分类 F1：不可得</div>'
            '<div class="metric">多分类 Macro-F1：不可得</div>'
            '<p>（缺少 true_label：离线评估指标不可得，未计算；预测结果与损失不受影响。）</p>'
        )

    recall_rows = "".join(
        f"<tr><td>{html.escape(str(k))}</td><td>{'' if v is None else f'{v:.4f}'}</td></tr>"
        for k, v in per_recall.items()
    )

    # 诊断降级提示：缺可选诊断列时在简报顶部明示（不静默失败）
    degraded = inputs.degraded or []
    degraded_html = ""
    if degraded:
        degraded_html = (
            '<div class="disclaimer">诊断降级：数据缺少可选列 '
            + html.escape("、".join(str(c) for c in degraded))
            + '，依赖这些列的判据已跳过，检测能力下降，相关结论仅供参考。</div>'
        )

    # 风机质量/风资源小节（仅风电），无 quality 时给占位
    if quality:
        qual_html = _kpi_html(quality)
    else:
        qual_html = "<p>（无风机质量数据）</p>"
    # 低 PR 诊断小节（仅光伏），无 low_pr 时给占位
    low_pr_html = _table_html(low_pr, max_rows=20)
    # 数据质量小节
    qual_section = quality_html(data_quality) if data_quality is not None else "<p>（无数据质量信息）</p>"
    # 可恢复损失一句话摘要
    if recoverable:
        recoverable_html = (f"{recoverable.get('recoverable_kwh', 0):,.1f} kWh / "
                            f"{recoverable.get('recoverable_yuan', 0):,.2f} 元"
                            f"（其中欠性能 {recoverable.get('underperform_kwh', 0):,.1f} kWh、"
                            f"漂移 {recoverable.get('drift_kwh', 0):,.1f} kWh）")
    else:
        recoverable_html = "（无可恢复损失数据）"

    body = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{html.escape(title)}</title>
<style>
body{{font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;margin:24px;color:#1f2937;background:#f8fafc;}}
.disclaimer{{background:#fef3c7;border-left:5px solid #f59e0b;padding:10px 14px;margin-bottom:16px;font-weight:600;color:#92400e;}}
h1{{font-size:22px;}} h2{{font-size:16px;margin-top:24px;border-left:4px solid #2563eb;padding-left:8px;}}
.kpi-grid{{display:flex;flex-wrap:wrap;gap:12px;margin:12px 0;}}
.kpi{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px 16px;min-width:130px;box-shadow:0 1px 2px rgba(0,0,0,.04);}}
.kpi-label{{font-size:12px;color:#6b7280;}}
.kpi-value{{font-size:20px;font-weight:700;color:#111827;margin-top:4px;}}
table.tbl,tbl{{border-collapse:collapse;width:100%;background:#fff;font-size:13px;margin-top:8px;}}
table.tbl th,table.tbl td,tbl th,tbl td{{border:1px solid #e5e7eb;padding:6px 10px;text-align:left;}}
table.tbl th{{background:#eff6ff;}}
.metric{{display:inline-block;background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:8px 14px;margin:4px 8px 4px 0;}}
.footer{{margin-top:28px;color:#9ca3af;font-size:12px;border-top:1px solid #e5e7eb;padding-top:10px;}}
</style></head><body>
<div class="disclaimer">⚠️ {html.escape(DISCLAIMER)} 数据来源：内置合成 SCADA 数据生成器。</div>
{degraded_html}
<h1>{html.escape(title)}</h1>
<p>场站类型：{html.escape(kind)} ｜ 生成时间：{pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

<h2>一、关键指标 (KPI)</h2>
{_kpi_html(kpis)}

<h2>一之二、数据质量</h2>
{qual_section}

<h2>二、异常检测评估</h2>
{metric_html}
<table class="tbl"><tr><th>类别</th><th>召回率</th></tr>{recall_rows}</table>

<p><b>按类误报/漏报诊断（离线真值对照）</b></p>
{attr_html}

<h2>三、损失与经济</h2>
{_kpi_html(loss_summary)}
<p>可恢复损失（欠性能+漂移，内部可修复）：{recoverable_html}</p>

<h2>四、异常损失明细（按类型）</h2>
{_table_html(anomaly_by_cat)}

<h2>五、月度损失报表</h2>
{_table_html(monthly_loss, max_rows=12)}

<h2>六、风机质量与风资源</h2>
{qual_html}

<h2>七、低 PR 日诊断</h2>
{low_pr_html}

<h2>八、图表摘要</h2>
{chart_html or '<p>（无图表）</p>'}

<div class="footer">
本报告由《新能源场站 SCADA 性能评估与异常诊断平台》自动生成。<br>
{html.escape(DISCLAIMER)}<br>
</div>
</body></html>"""
    p.write_text(body, encoding="utf-8")
    return p


def export_all(df_loss: pd.DataFrame, metrics: dict = None, loss_summary: dict = None,
               out_dir=None, kind: str = "wind", price: float = C.DEFAULT_PRICE,
               kpis: dict | None = None, chart_html: str | None = None,
               low_pr: pd.DataFrame | None = None,
               quality: dict | None = None,
               data_quality=None,
               recoverable: dict | None = None,
               attribution_frame: pd.DataFrame | None = None,
               inputs: ReportInputs | None = None,
               degraded: list | None = None) -> dict:
    """一次性导出报告，返回路径字典。

    推荐：`export_all(df_loss, out_dir=..., inputs=ReportInputs(...))`。
    兼容旧式：传 metrics/loss_summary/kpis/low_pr/quality/data_quality/recoverable 关键字。
    """
    if inputs is not None:
        metrics = inputs.metrics or (metrics or {})
        loss_summary = inputs.loss_summary or (loss_summary or {})
        kpis = inputs.kpis or kpis
        kind = inputs.kind or kind
        low_pr = inputs.low_pr if inputs.low_pr is not None else low_pr
        quality = inputs.quality if inputs.quality is not None else quality
        data_quality = inputs.data_quality if inputs.data_quality is not None else data_quality
        recoverable = inputs.recoverable if inputs.recoverable is not None else recoverable
        chart_html = inputs.chart_html if inputs.chart_html is not None else chart_html
        attribution_frame = inputs.attribution_frame if inputs.attribution_frame is not None else attribution_frame
        degraded = inputs.degraded if inputs.degraded is not None else degraded
    metrics = metrics or {}
    loss_summary = loss_summary or {}
    out = ensure_dir(out_dir)
    kpis = kpis or {}
    anomaly_by_cat = None
    monthly_loss = None
    if df_loss is not None and not df_loss.empty and "loss_category" in df_loss.columns:
        anomaly_by_cat = aggregate_by_category(df_loss)
        monthly_loss = monthly_loss_report(df_loss)

    summary_path = export_summary_csv(
        {**kpis, **loss_summary,
         "二分类F1": metrics.get("binary", {}).get("f1", None),
         "多分类MacroF1": metrics.get("multiclass", {}).get("macro_f1", None),
         "电价_元每kWh": price},
        out / f"summary_{kind}.csv")
    anomaly_path = export_anomaly_csv(df_loss, out / f"anomaly_{kind}.csv")
    paths = {"summary": summary_path, "anomaly": anomaly_path}
    # 光伏低 PR 诊断单独导出
    if low_pr is not None and not low_pr.empty:
        paths["low_pr"] = _export_df_csv(low_pr, out / f"low_pr_{kind}.csv")
    html_path = export_html_report(
        out / f"report_{kind}.html",
        inputs=ReportInputs(
            kpis=kpis, metrics=metrics, loss_summary=loss_summary,
            anomaly_by_cat=anomaly_by_cat, monthly_loss=monthly_loss, low_pr=low_pr,
            quality=quality, data_quality=data_quality, recoverable=recoverable,
            attribution_frame=attribution_frame, chart_html=chart_html, kind=kind,
            degraded=degraded))
    paths["html"] = html_path
    return paths
