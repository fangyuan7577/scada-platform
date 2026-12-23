# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.12）：光伏漂移改温度归一化产额比，误报 52→0、F1 0.942→0.963，全面改善。
> 摩擦点：①固定产额阈值会把高温折减的正常样本误判——**任何"效率/产额"类判据都要先按温度（或其他影响因子）归一化**再判阈值。
> ②调参必须先离线试算 P/R/各类召回再落代码（本轮已如此）。删除已完成项，只留 1 个主目标。

## 唯一主目标
**风电模型：Weibull 风速分布拟合与风资源评估**（优先级 2 剩余项）。
现状：合成风速用 Weibull 生成，但项目**无 Weibull 参数拟合/风功率密度/理论发电量估算**能力。

## 验收标准（可量化）
1. 新增 `wind_model.fit_weibull(speed) -> dict`：用 scipy 或 numpy 估计 Weibull `k`(形状)、`c`(尺度)，
   返回 `{k, c, mean, n}`；另给 `wind_power_density(speed, air_density=1.225) -> float`（W/m²，= ½ρ·E[v³]）。
2. 提供 `weibull_theoretical_energy(k, c, rated_kw, v_in, v_r, v_out) -> float`：按 Weibull 分布积分
   功率曲线得年理论发电量（kWh），并与分箱率积分口径对比，**偏差< 5%**。
3. `evaluate_wind.summary` 增 `Weibull_k` / `Weibull_c`（向后兼容）。
4. `pytest -q` 全绿且用例数 ≥ 150；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失/PR偏差不回归。
5. 新增 ≥5 测试（拟合参数合理区间、功率密度正值、理论电量与积分一致性、summary 新键、空输入）。
6. docs/FORMULAS.md §1 增「Weibull 拟合与风功率密度」口径。

## 次目标（最多 2 个）
- 次 1：看板 Tab2 展示 Weibull k/c（用 kpi_row）。
- 次 2：`config.py` 增 `AIR_DENSITY_DEFAULT=1.225`。

## 已知风险
- Weibull 拟合对截断（切出/停机）敏感：应只用**风速本身**（不做功率筛选），并说明样本口径。
- 理论电量积分与分箱积分口径不同（连续 vs 离散），需写清积分方法与数值容差，避免"看起来不一致"误判。
- 不得改动异常检测与损失逻辑（本包只新增风资源评估能力）。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义（分子分母）与门槛再实施。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
