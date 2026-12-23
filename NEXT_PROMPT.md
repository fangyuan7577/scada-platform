# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.22）：误报/漏报诊断面板完成，Tab4 + HTML 均接入，无真值安全跳过，203 passed + 1 skipped。
> 摩擦点：①`ReportInputs` 新增字段后，`_to_inputs` 靠 dataclass 字段集自动生效、无需手改——dataclass 收敛的收益体现；
> ②HTML f-string 段落增删后已确认无重复/丢失。删除已完成项，只留 1 个主目标。

## 唯一主目标
**光伏 PR 温度修正口径升级：把解析期望 PR 的固定温度系数升级为可配置 + 输出温度修正灵敏度**（优先级 3）。
现状：`validate_pv.analytical_pr` 用固定 `PV_TEMP_COEFF=-0.004`；无"温度对 PR 影响的量化"。

## 验收标准（可量化）
1. 新增 `pv_model.pr_temp_sensitivity(df) -> dict`：分别用 γ=−0.003/−0.004/−0.005 计算日聚合期望 PR，
   输出三档 `pr_ref_gamma` 与相对基准的 ΔPR（百分点），量化温度系数不确定性对 PR 结论的影响。
2. 断言：三档 PR 单调（γ 越负 PR 越低），且极差 `spread_pp` 在合理区间（0.1~5 百分点）。
3. `docs/FORMULAS.md §2` 补「温度系数灵敏度」口径；README 无需改。
4. `pytest -q` 全绿且用例数 ≥ 207；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
5. 新增 ≥4 测试（三档键、单调性、spread 区间、空输入）。

## 次目标（最多 2 个）
- 次 1：看板 Tab3 显示「PR 温度灵敏度 spread」一句（可选）。
- 次 2：把三档 γ 放 `config.py`（可选）。

## 已知风险
- 只做**离线灵敏度分析**，不改变 `analytical_pr` 主口径（避免影响 v0.1.7 的偏差基线）。
- 复用 `daily_compare_pr` 的日聚合口径，别新造一套 PR 定义。
- 若 spread 不在合理区间，先核对手算再改，禁止硬凑。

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
