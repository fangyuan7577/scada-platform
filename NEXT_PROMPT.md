# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.20）：ReportInputs dataclass 完成，旧签名完全兼容、192 passed + 1 skipped。
> 摩擦点：①重构时最容易漏改调用点——本轮同步改了 cli/ui_tabs，靠全量测试兜住。②兼容性用"旧式位置参数"测试锁死，避免未来回归。
> 删除已完成项，只留 1 个主目标。

## 唯一主目标
**异常诊断：为「限电 vs 降额」增加状态码与功率截断的交叉校验，降低 curtailment/shutdown 混淆**（优先级 4）。
现状：curtailment 仅靠 status==1；若状态码缺失或误标，可能漏判。需加"功率被平坦截断"的独立佐证。

## 验收标准（可量化）
1. 新增 `anomaly.detect_curtailment_by_cap(df, window=6) -> np.ndarray`：基于滚动窗口检测
   功率在非满发区出现"顶部平坦"（同一值重复占比高且低于额定 0.9），作为限电佐证（不使用 true_label）。
2. `detect_wind` / `detect_pv`：当 status 缺失或非限电，但功率截断证据强时，判 curtailment（仅当不误伤 normal）。
3. 断言：风电/光伏 curtailment 召回保持 ≥0.98；二分类 precision 不降（风电≥0.99、光伏≥0.996）；
   F1 不降（风电≥0.982、光伏≥0.963）。
4. `pytest -q` 全绿且用例数 ≥ 196；`compileall`、无 `\ufffd`；损失不变。
5. 新增 ≥4 测试（平坦检测正例/负例、状态缺失仍可判、指标不回归、空输入）。

## 次目标（最多 2 个）
- 次 1：把 window/ratio 阈值放入 `config.py`。
- 次 2：docs/FORMULAS.md §3 补「功率截断佐证」说明。

## 已知风险
- 平坦截断易与"满发平台"混淆：**必须排除额定附近（power≥0.9·P_rated）**，否则满发会被误判限电。
- 提召回不得伤 precision：改后必须重算混淆矩阵核对 normal→curtailment 是否新增误报。
- 若达不到指标，如实记录，禁止放宽断言。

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
