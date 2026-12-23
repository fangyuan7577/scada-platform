# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.14）：报告已集成低 PR 诊断与风机质量小节，159 测试全绿。
> 摩擦点：①`export_all` 里我曾写了个 `if False else` 的临时表达式，已清理为独立 `_export_df_csv` 辅助——**不留临时代码**。
> ②HTML 拼接新增段落保持双花括号转义一致。删除已完成项，只留 1 个主目标。

## 唯一主目标
**数据质量报告：把清洗阶段质量摘要做成可导出的质量报告（缺失率/越限/重复/状态分布）**（优先级 1 收尾）。
现状：`io_utils.QualitySummary` 有数据，但只在看板 Tab1 展示；**无独立质量报告 CSV/HTML**，不利交接与追溯。

## 验收标准（可量化）
1. 新增 `report.export_quality(df, quality, path)`：导出质量报告 CSV（每字段缺失率 + 总量指标）。
2. 新增 `report.quality_html(quality) -> str` 片段或在 HTML 简报中增「数据质量」小节（缺失率表、重复数、越限数、状态分布）。
3. `pytest -q` 全绿且用例数 ≥ 163；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失/PR偏差不回归。
4. 新增 ≥4 测试（质量 CSV 列结构、HTML 片段含关键指标、空/无状态不崩、编码无乱码）。

## 次目标（最多 2 个）
- 次 1：README「交付物与契约」补 quality 报告。
- 次 2：docs/FORMULAS.md §5 补「数据质量报告」说明。

## 已知风险
- `QualitySummary.missing_rate` 是 dict，导出需转成规整两列表；空 dict 要处理。
- 无状态列（status/inverter_status 都缺）时 status_counts 为空，报告要显示"无状态字段"而非报错。
- 只改报告层，不动清洗与计算逻辑（避免牵动指标）。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义与门槛再实施。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
