# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘：上一轮"上传健壮性"完成（v0.1.4，94 绿）。摩擦点：①范围曾偏大（同时想改损失/看板），
> 已收敛为单点；②`read_csv_robust` 已覆盖编码/分隔符/中文表头，数据接入层不再是最痛点。
> 合并重复规则、删除已完成项，只留 1 个主目标。

## 唯一主目标（本轮只做这一个）

**提升传感器漂移（sensor_drift）识别召回，同时控制误报。**
现状：风电 sensor_drift 召回 0.70、光伏 0.44，是四类异常中最弱项；其余三类召回≈1.0。

## 验收标准（可量化）

1. 风电 sensor_drift 召回 ≥ 0.80；光伏 sensor_drift 召回 ≥ 0.60。
2. 二分类 F1 不低于现状（风电 0.982 / 光伏 0.920），即**不允许以误报换召回**。
3. 仍**不使用 true_label 作特征**（删除 true_label 后 pred_label 完全一致）。
4. `pytest -q` 全绿且用例数 ≥ 100；`compileall src app.py` 通过；无 `\ufffd`。
5. 至少新增 4 个针对性测试（含"删 true_label 结果不变"回归）。
6. 指标写进 PROJECT_STATE / CHANGELOG，指标必须真实计算、禁止硬编码。

## 次目标（最多 2 个，可做可不做）

- 次 1：把 sensor_drift 判据的阈值（风速残差/产额）做成 `config.py` 常量，便于调参与追溯。
- 次 2：在 `docs/FORMULAS.md` 补 sensor_drift 判据公式与阈值说明。

## 已知风险

- 提召回易引入误报：必须在同一 seed 上同时看 recall 与 precision，二分类 F1 不得下降。
- 阈值依赖合成数据统计特性，换数据可能失效——阈值必须放进 config 并注明假设。
- 光伏 drift 与 underperform 特征重叠（都表现为 PR 偏低），区分需靠 `dc_yield`（发电侧产额）而非 PR。

## 禁止事项（硬约束，不得删除）

- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`。
- **禁止用 true_label 作为异常检测输入特征。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标，禁止同时开多个大功能。
