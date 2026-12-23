# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.13）：Weibull 拟合/风功率密度/理论电量已落地，quad 与网格积分偏差≈0.0%。
> 摩擦点：①numpy 2.x 移除了 `np.trapz`（用 `np.trapezoid`）——脚本里注意；②`write`/`emit` 长文件后已核对行数。
> 删除已完成项，只留 1 个主目标。

## 唯一主目标
**报告导出增「光伏低 PR 诊断 + 风电分箱质量 + Weibull」摘要，并统一 CSV 编码与列**（优先级 6）。
现状：`report.export_all` 只导汇总/异常清单/HTML；新加的诊断能力（低PR表、分箱质量、Weibull）未进报告。

## 验收标准（可量化）
1. `report.export_all` 增加导出 `low_pr_<kind>.csv`（若有 low_pr_diag）与在 HTML 增「风机质量/风资源」小节（含 Weibull k/c、分箱覆盖率）。
2. HTML 简报含 `disabled` 安全渲染：所有新增表格经 `_table_html` 转义，无 `\ufffd`。
3. `pytest -q` 全绿且用例数 ≥ 158；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失/PR偏差不回归。
4. 新增 ≥4 测试（导出 low_pr CSV、HTML 含新小节、无数据不崩、编码无乱码）。

## 次目标（最多 2 个）
- 次 1：README「交付物与契约」表补新增导出文件。
- 次 2：docs/FORMULAS.md §5 补「报告小节」说明。

## 已知风险
- HTML 拼接注意 f-string 花括号转义（已有模板用了双花括号，新增段落保持一致）。
- 无 low_pr_diag（风电）时要优雅跳过，不得 KeyError。
- 只改报告层，不动计算与异常逻辑。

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
