"""报告导出：汇总 CSV、异常清单 CSV、HTML 简报。

HTML 简报含 KPI、图表摘要（内嵌 Plotly）、免责声明。
顶部固定注明：合成数据演示 / 售前估算口径，不构成运行考核依据。
"""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from . import config as C
from .loss_econ import aggregate_by_category, monthly_loss_report

DISCLAIMER = "合成数据演示 / 售前估算口径，不构成运行考核依据。"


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
        f'<div class="kpi-value">{html.escape(str(v))}</div></div>'
        for k, v in kpis.items()
    )
    return f'<div class="kpi-grid">{items}</div>'


def _table_html(df: pd.DataFrame, max_rows: int = 20) -> str:
    if df is None or df.empty:
        return "<p>无数据</p>"
    return df.head(max_rows).to_html(index=False, border=0, classes="tbl")


def export_html_report(path, *, title: str = "新能源场站 SCADA 性能评估简报",
                       kpis: dict, metrics: dict, loss_summary: dict,
                       anomaly_by_cat: pd.DataFrame | None = None,
                       monthly_loss: pd.DataFrame | None = None,
                       low_pr: pd.DataFrame | None = None,
                       quality: dict | None = None,
                       chart_html: str | None = None,
                       kind: str = "wind") -> Path:
    """生成 HTML 简报。chart_html 为可选的 Plotly 内嵌 div。

    low_pr：光伏低 PR 诊断表（仅光伏有）；quality：风机质量/风资源摘要 dict（仅风电有）。
    """
    p = Path(path)
    ensure_dir(p.parent)
    binary = metrics.get("binary", {}) if metrics else {}
    multi = metrics.get("multiclass", {}) if metrics else {}
    per_recall = multi.get("per_class_recall", {}) if multi else {}

    recall_rows = "".join(
        f"<tr><td>{html.escape(str(k))}</td><td>{'' if v is None else f'{v:.4f}'}</td></tr>"
        for k, v in per_recall.items()
    )

    # 风机质量/风资源小节（仅风电），无 quality 时给占位
    if quality:
        qual_html = _kpi_html(quality)
    else:
        qual_html = "<p>（无风机质量数据）</p>"
    # 低 PR 诊断小节（仅光伏），无 low_pr 时给占位
    low_pr_html = _table_html(low_pr, max_rows=20)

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
<h1>{html.escape(title)}</h1>
<p>场站类型：{html.escape(kind)} ｜ 生成时间：{pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}</p>

<h2>一、关键指标 (KPI)</h2>
{_kpi_html(kpis)}

<h2>二、异常检测评估</h2>
<div class="metric">二分类 Precision：{binary.get('precision', 0):.4f}</div>
<div class="metric">二分类 Recall：{binary.get('recall', 0):.4f}</div>
<div class="metric">二分类 F1：{binary.get('f1', 0):.4f}</div>
<div class="metric">多分类 Macro-F1：{multi.get('macro_f1', 0):.4f}</div>
<table class="tbl"><tr><th>类别</th><th>召回率</th></tr>{recall_rows}</table>

<h2>三、损失与经济</h2>
{_kpi_html(loss_summary)}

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


def export_all(df_loss: pd.DataFrame, metrics: dict, loss_summary: dict,
               out_dir, kind: str = "wind", price: float = C.DEFAULT_PRICE,
               kpis: dict | None = None, chart_html: str | None = None,
               low_pr: pd.DataFrame | None = None,
               quality: dict | None = None) -> dict:
    """一次性导出报告，返回路径字典。

    low_pr：光伏低 PR 诊断表（仅光伏传）；quality：风机质量/风资源摘要（仅风电传）。
    """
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
        out / f"report_{kind}.html", kpis=kpis, metrics=metrics,
        loss_summary=loss_summary, anomaly_by_cat=anomaly_by_cat,
        monthly_loss=monthly_loss, low_pr=low_pr, quality=quality,
        chart_html=chart_html, kind=kind)
    paths["html"] = html_path
    return paths
