# NEXT_PROMPT — 下一轮唯一目标

> 复盘（v0.1.29 收尾）：第二轮三轮更新完成——v0.1.27 风电缺 rotor_rpm/status 静默过度诊断、
> v0.1.28 光伏缺 dc_power_kw/module_temp 静默误报、v0.1.29 capacity_factor_gap 小时数口径；
> 278 passed + 1 skipped，本地 3 个 commit（bf966fe / 5983598 / 96e6908），未 push。
> 用户已授权修复缺陷类改动（core 文件 anomaly.py / wind_model.py / pv_model.py 等可改，须在说明写「本次经授权改动了 `<文件>`」）。
> 摩擦点：①缺列修复要同时核对「有完整列时逐行不变」与「缺列指标不退化为更差」，只断言后者会漏回归；
> ②补测试前先跑探针量化改前/改后（正常→误报数、F1、召回），断言按修复后的正确行为写；
> ③PowerShell 内联 Python 含引号/反斜杠易被解析坏，探针一律先写成 `.py` 文件用 `.venv` Python 执行。

## 唯一主目标
**修复光伏 `pv_model.evaluate_pv` 在缺 `dc_power_kw` 时把「逆变器效率均值」报成 0.0（看起来像效率 0%，实为不可得）的静默误导**
现状：`src/pv_model.py::evaluate_pv` 里 `inv_eff` 列不存在/全 NaN 时 `inv_eff_mean = 0.0`；
实测完整列 0.9168 → 缺 `dc_power_kw` 时变成 0.0，看板 KPI 直接显示「逆变器效率 0.0」。全天夜间数据也要保持原「非 NaN」的回归测试。

## 验收标准（可量化）
1. 缺 `dc_power_kw`（或 `inv_eff` 不可得）时，`summary["逆变器效率均值"]` 返回 `None`（不是 0.0），
   且 `evaluate_pv` 结果的 `degraded`/说明字段中可见 `dc_power_kw`；完整列时仍为 0.9168。
2. 全天夜间（有 dc 列但全 0）现有测试 `test_evaluate_pv_all_night_no_nan_inv_eff`（期望 0.0）不得破坏——
   区分「列缺失」与「列存在但夜间无有效值」两种情况。
3. `low_pr_diagnosis` 缺 dc 时 `inv_eff_median` 已为 None、cause 不变（14 天不变），补测试锁定。
4. 新增 ≥4 测试；`pytest -q` 全绿且 ≥282 passed；`compileall`、`scripts/check_encoding.py` OK；风电与光伏 F1/损失不回归。

## 已知风险
- `evaluate_pv` 返回的 summary 键被 ui_tabs/report 读取（`s.get("逆变器效率均值")`），None 渲染成 "None" 可接受但要核对看板不崩。
- 只改「不可得时的返回值与可见性」，不要改正常路径的逆变器效率计算与任何阈值。

## 次目标（最多 2 个）
- 次 1：`docs/FORMULAS.md` §2.3 逆变器效率补「缺 dc 时不可得」口径说明。
- 次 2：CHANGELOG / PROJECT_STATE / README / AGENTS 用例数同步；README §9 已知局限更新该项。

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
- **核心诊断/评估口径文件（`anomaly.py`、`wind_model.py`、`loss_econ.py`、`pv_model.py`、`metrics.py`、`config.py`、`validate_pv.py`）改动仅限用户已授权的缺陷修复；正常口径/阈值变更仍需另行取得授权。**
