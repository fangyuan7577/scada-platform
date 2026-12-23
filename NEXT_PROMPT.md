# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.19）：可恢复损失拆分完成（四类求和=总损失、可恢复≤总损失），187 passed + 1 skipped。
> 摩擦点：①report.py 参数已较多（low_pr/quality/data_quality/recoverable…），**下轮起报告参数建议改用 dataclass 打包**，避免位置/命名混乱。
> ②每轮末脚本重排 PROJECT_STATE 5.x 编号已成习惯动作。删除已完成项，只留 1 个主目标。

## 唯一主目标
**报告参数重构：用 `ReportInputs` dataclass 收敛 export_html_report/export_all 的众多可选参数**（优先级 7，降低后续维护成本）。
现状：`export_html_report` / `export_all` 有 8~9 个关键字参数，调用点易错。

## 验收标准（可量化）
1. 新增 `report.ReportInputs` dataclass（kpis/metrics/loss_summary/anomaly_by_cat/monthly_loss/
   low_pr/quality/data_quality/recoverable/chart_html/kind），字段与原参数一一对应。
2. `export_html_report(path, *, inputs: ReportInputs)` 与 `export_all(..., inputs=ReportInputs(...))`
   改为接收 dataclass；**保留旧签名兼容**（旧 kwargs 仍可用，内部转 dataclass），旧测试不改全部通过。
3. `pytest -q` 全绿且用例数 ≥ 191；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
4. 新增 ≥4 测试（dataclass 构造、按 dataclass 导出文件、旧 kwargs 兼容、缺省字段安全）。

## 次目标（最多 2 个）
- 次 1：README 无需改（内部重构）。
- 次 2：`app`/`ui_tabs`/`cli` 三处调用点改用 dataclass（若时间允许）。

## 已知风险
- 兼容性最易出错：必须让**现有所有导出测试保持通过**（不删断言）。先跑全量确认旧路径仍绿。
- 重构不得改变 HTML 内容结构（否则快照类断言可能失效）。
- 只重构报告层，不动计算与异常逻辑。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义与门槛再实施。
- `.bat` 一律纯 ASCII；PROJECT_STATE 5.x 编号每轮末用脚本重排。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
