# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.18）：CLI 三子命令落地并复用 pipeline/report，181 passed + 1 skipped。
> 摩擦点：①CLI 里 `Path(args.out).mkdir(...) if hasattr(...)` 这类单行条件副作用可读性差——未来写显式 if。
> ②PROJECT_STATE 5.x 编号已用脚本统一重排（每轮末执行）。删除已完成项，只留 1 个主目标。

## 唯一主目标
**风电损失经济：限电 vs 欠性能的损失拆分与「可恢复损失」估算**（优先级 5 剩余项）。
现状：`loss_econ` 按 pred_label 归因，但未区分「限电（外部可控/可追偿）」与「设备欠性能（内部可修复）」，
也无"若消除欠性能可挽回电量/金额"的估算。

## 验收标准（可量化）
1. 新增 `loss_econ.recoverable_loss(df_loss) -> dict`：按类别拆分损失电量/金额，输出
   `curtailment_kwh`（限电，外部）、`underperform_kwh`（欠性能，内部可修复）、`drift_kwh`、
   `other_kwh`，以及 `recoverable_kwh / recoverable_yuan`（= 欠性能 + 漂移，视为可修复部分）。
2. 断言：四类之和 = 总损失（相对误差 < 1%）；`recoverable_kwh <= 总损失`。
3. 看板 Tab5 增「可恢复损失」KPI 与拆分表；HTML 简报增一句可恢复损失摘要。
4. `pytest -q` 全绿且用例数 ≥ 185；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、总损失不变。
5. 新增 ≥4 测试（四类求和、可恢复≤总损失、空输入、金额口径一致）。

## 次目标（最多 2 个）
- 次 1：README 损失小节补「可恢复损失」口径一句。
- 次 2：docs/FORMULAS.md §4 补可恢复损失公式。

## 已知风险
- 归因基于 `pred_label`（预测），非真值；拆分口径须在文档写明"售前估算"。
- 不得改变既有总损失计算（只做拆分统计），避免牵动核对基线。
- 电价沿用 `price` 参数，金额 = 电量 × 电价，与既有口径一致。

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
