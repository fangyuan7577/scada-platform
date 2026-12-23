# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.6）：月度损失报表已落地并接入看板/报告，补齐 LICENSE 与 README 许可节。
> 摩擦点：①`Get-Content` 按 GBK 显示 README 曾看似乱码，实为终端显示问题（文件本身有效 UTF-8）——
> 以后核对编码一律用 Python 读字节，不用 PowerShell 管道。②本轮范围略宽（报表+许可），下轮收敛为单点。
> 删除已完成项，只留 1 个主目标。

## 唯一主目标
**对标验证：与独立实现（pvlib 风格解析算例）做光伏 PR 偏差表，量化我们 PV 模型的偏差。**
现状：`pv_model` 只有自洽计算，无外部交叉校验；无法回答"我们的 PR 有多少误差"。

## 验收标准（可量化）
1. 新增 `src/validate_pv.py::compare_pr(df) -> DataFrame`：对给定光伏数据，用两套独立口径算 PR——
   (a) 本平台 `pv_model.performance_ratio`；(b) 解析算例（POA/1000×容量，含简单温度修正），输出逐时段 `pr_ours`、`pr_ref`、`abs_diff`。
2. 生成偏差汇总：`mean_abs_diff`、`p95_abs_diff`、`max_abs_diff`，并断言在合成数据上 `mean_abs_diff < 0.02`（2 个百分点）。
3. 输出 `reports/pv_pr_deviation.csv`（逐时段）与一段 Markdown 偏差摘要（写入 docs 或 README）。
4. `pytest -q` 全绿且用例数 ≥ 110；`compileall` 通过；无 `\ufffd`；指标不得回归（风电 F1≥0.982、光伏 F1≥0.942、损失不变）。
5. 新增 ≥4 测试（函数列结构、偏差门限、空输入、报告文件生成）。

## 次目标（最多 2 个）
- 次 1：README 增「对标验证」小节，附偏差表与口径说明。
- 次 2：docs/FORMULAS.md 补「PR 两套口径对比」说明。

## 已知风险
- 解析算例与本平台口径差异需**明确写清假设**（温度修正、系统损失是否计入），否则偏差无意义。
- 不得用本平台同一函数"自比自"充数——ref 口径必须独立实现（不可直接复用 `performance_ratio`）。
- 偏差阈值若达不到，如实记录真实偏差，**禁止调参凑数或硬编码**。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖；对标实现优先标准库 + numpy。
- 只开 1 个主目标；凡改阈值先离线试算再改代码。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
