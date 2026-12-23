# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.21）：Weibull 理论 CF vs 实际 CF 对标完成（gap≈0.0345≈损失率量级），198 passed + 1 skipped。
> 摩擦点：①原定「限电平坦截断」在本合成数据上不成立（限电为随机 cap、383 个功率值），**发现数据不支撑时要果断换目标、不为指标硬凑**，并如实记入 CHANGELOG。
> ②先离线量化再动手，避免白做一轮。删除已完成项，只留 1 个主目标。

## 唯一主目标
**异常诊断：`attribution_summary` 结果接入看板与报告，形成「误报/漏报诊断」面板**（优先级 4，闭环可解释性）。
现状：`anomaly.attribution_summary` 已实现（离线 TP/FP/FN），但只在测试里用，未在看板/报告呈现。

## 验收标准（可量化）
1. `pipeline` 统一字典增 `attribution`（= `anomaly.attribution_summary(df)`，用 true_label 仅作离线对照）。
2. 看板 Tab4 增「误报/漏报诊断」表（各类别 TP/FP/FN + precision/recall），并注明"真值仅离线评估用"。
3. HTML 简报「异常检测评估」小节增按类 TP/FP/FN 表。
4. `pytest -q` 全绿且用例数 ≥ 202；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
5. 新增 ≥4 测试（pipeline 含 attribution、看板函数可调用不崩、HTML 含诊断表、无真值时安全）。

## 次目标（最多 2 个）
- 次 1：README 说明该面板仅供离线评估。
- 次 2：docs/FORMULAS.md §3 补「按类 TP/FP/FN」口径。

## 已知风险
- **红线**：attribution 只能用 true_label 做离线对照，禁止回流成检测特征；上传无 true_label 数据时该面板应显示"无真值，跳过"。
- 不改检测逻辑与阈值，只做展示与传递。
- HTML 表格注意转义。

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
- 发现数据不支撑某目标时果断换目标，不为指标硬凑。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
