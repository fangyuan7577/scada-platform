# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.16）：打包静态校验完成，并**修复真实问题**——三个 `.bat` 原含中文违反纯 ASCII 规则（cmd 会断行），已改纯 ASCII。
> 摩擦点：①未来写 `.bat` 一律纯 ASCII，中文提示交给 Python/Streamlit；②`test_packaging` 用 `decode('ascii', strict)` 恰好抓到该缺陷，说明"静态断言能抓真 bug"。
> 删除已完成项，只留 1 个主目标。

## 唯一主目标
**看板交互补强：异常诊断页增加「按小时异常热力/汇总」与可下载的异常清单**（优先级 6）。
现状：Tab4 有混淆矩阵与时间线，但**无按类别×月份汇总表**，也无异常清单下载（清单只在 Tab6）。

## 验收标准（可量化）
1. 新增 `metrics.anomaly_by_month(detected) -> DataFrame`：按 `pred_label` × 月份统计异常计数（列为各标签）。
2. Tab4 增：异常按类别×月汇总表 + 「下载异常清单 CSV」按钮（复用现有 `to_csv_bytes`）。
3. `pytest -q` 全绿且用例数 ≥ 175；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
4. 新增 ≥4 测试（anomaly_by_month 列/求和、空/无 pred_label 安全、跨月正确性）。

## 次目标（最多 2 个）
- 次 1：README 增一句 Tab4 能力说明。
- 次 2：docs/FORMULAS.md §3 补「异常按月汇总」口径。

## 已知风险
- 无 `pred_label` 或 `timestamp` 列时该函数应返回空表而非报错（复用 aggregate_by_period 思路）。
- 只增展示与纯统计函数，不改检测逻辑与阈值（避免牵动 F1）。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义与门槛再实施。
- `.bat` 一律纯 ASCII（中文提示走 Python/Streamlit）。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
