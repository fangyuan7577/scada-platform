# NEXT_PROMPT — 下一轮唯一目标

> 复盘（v0.1.32 收尾）：第三轮三轮更新完成——v0.1.30 光伏缺 dc 时逆变器效率不再报 0.0、
> v0.1.31 无 true_label 时评估指标不再显示 0.0、v0.1.32 长缺口不再线性插值伪造 + 未知损失不再当 0；
> 309 passed + 1 skipped，本地 3 个提交（779c6a8 / 6f60edf / 34a969a），未 push。
> 用户已授权缺陷类改动（core 文件 io_utils.py / loss_econ.py / anomaly.py / wind_model.py / pv_model.py 等可改，
> 须在说明写「本次经授权改动了 `<文件>`」）；正常口径/阈值变更仍需另行取得授权。
> 摩擦点：①探针先量化「修复前 vs 修复后」再写测试；②长缺口插值缺陷靠「人为把 10 h 设 NaN」才暴露，
> 回归测试要保留这种构造；③`tests/test_missing_gap.py::test_wind_long_gap_f1_does_not_collapse` 断言 F1≈基线，不是硬编码 0.9732；
> ④PowerShell 内联 Python 易解析坏，探针一律写成 `.py` 文件交给 `.venv` Python 执行。

## 唯一主目标
**修复 `pv_model.pr_temp_sensitivity` 在不可得时返回「全 0」的静默误导。**
现状：`src/pv_model.py::pr_temp_sensitivity` 的 `empty = {"gamma_-0.003": 0.0, ..., "spread_pp": 0.0, "n_samples": 0}`，
缺 `module_temp` / `poa`、空输入、全夜间或数据全 NaN 时都返回这个全 0 字典；看板 Tab3 遇到 `if sens:`（非空 dict 恒真）
会把「PR 温度灵敏度 0.00 百分点 / 期望PR 0.0000」当正常结果展示，与「实测灵敏度确实为 0」无法区分。

## 验收标准（可量化）
1. 输入不可得（缺 `module_temp`/`poa`、空表、白天有效样本数 = 0）→ 返回**明确的不可得**：
   `gamma_*` 与 `spread_pp` 为 `None`（不是 0.0）、`n_samples == 0`、`delta_pp_vs_base == {}`；并带 `available: False`（或等价字段）。
2. 可用时（完整列全年合成数据，seed=42）：`gamma_-0.003=0.9027`、`gamma_-0.004=0.8899`、`gamma_-0.005=0.8772`、
   `spread_pp=2.543`、`n_samples=3890`、单调性成立——与现在完全一致，`available: True`。
3. 看板 Tab3：不可得时不显示 0.00 的 KPI（显示「不可得」或跳过该 KPI 并提示）；可用时显示数值不变。
4. 新增 ≥5 测试（缺 module_temp、缺 poa、空表、全夜间、完整列回归）；`pytest -q` 全绿且 ≥314 passed；
   `compileall`、`scripts/check_encoding.py` OK；风电/光伏检测指标与损失不变。
5. 已有 `tests/test_pr_sensitivity.py::test_sensitivity_empty` 断言 `spread_pp == 0.0` → **按修复后的正确行为改为 None**，
   在提交说明写清「行为变了什么、为什么」（不得为了变绿而放宽）。

## 次目标（最多 2 个）
- 次 1：`docs/FORMULAS.md §2.6` 补「不可得」口径（缺列/全夜间/空输入）。
- 次 2：CHANGELOG / PROJECT_STATE / README / AGENTS 用例数同步；README §9 删掉「剩余的静默问题」里对应的一条。

## 已知风险
- `pr_temp_sensitivity` 的返回值被 `pipeline` 放进 `res["pr_sensitivity"]`，看板用 `if sens:` 判断——empty dict 判断要调到 `available`/`n_samples`。
- 底层 `empty` 字典的键（gamma_* / delta_pp_vs_base / spread_pp / n_samples）被测试和文档引用，改值类型为 None 要同步测试与文档。
- 另一个已登记的候选（非本轮）：`wind_model.evaluate_wind` 缺 `status` 列时拟合功率曲线会把限电/欠性能/停机样本当正常运行样本
  （R² 0.9694→0.9263，无降级提示）——留给后续轮次，不要在本轮顺手改。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc` / `wss-capopt` 等其他仓库；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`/私用区；核对编码用 `scripts/check_encoding.py`。
- **禁止用 true_label 作为异常检测输入特征（仅可离线评估对照）。**
- 不主动 git push、不自动发 Release/tag（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- `.bat` 一律纯 ASCII；改 Markdown 标题后读回确认换行；`PROJECT_STATE.md` 的 5.x 标题每轮末脚本重排。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限 0.503）。
- **核心诊断/评估口径文件改动仅限用户已授权的缺陷修复；正常口径/阈值变更仍需另行取得授权。**
