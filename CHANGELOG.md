# Changelog

本文件记录《新能源场站 SCADA 性能评估与异常诊断平台》的版本变更。

## v0.1.39

### 修复（看板 `ui_guard` 未拦截「必需列存在但整列无有效数值」）
- **症状**：看板入口 `ui_guard.check_analysis_inputs` 仅用 `validate_schema` 查列名；上传 `power_kw` 全 NaN 的风电 CSV 被判「可分析」，
  进入 `run_analysis` 后产出全 0 损失 / 空曲线，用户看到「成功但全是 0」。v0.1.38 已修 CLI，看板这条入口仍未拦截。
- **修法**：新增 `io_utils.empty_required_cols(df, kind)`（非 timestamp 必需列 `notna().sum()==0` 即返回该列），
  `ui_guard.check_analysis_inputs` 在列名校验通过后调用它，命中即追加**阻断级**问题
  `必需列无有效数值（整列为空或全 NaN）：<列名>，无法分析。` 并返回；CLI `_read_input` 复用同一函数（消除双份逻辑）。
- **修后**：看板缺有效值的 `power_kw` / `wind_speed` / `poa` / `ac_power_kw` → 阻断（`is_usable=False` 并提示缺哪列）；
  少量 NaN / partial-year 仍可用；完整有效列 `check_analysis_inputs` 行为不变（返回空列表）。未改 `is_usable` 的提示级（样本过少/跨度不足）判定。
- 新增 `tests/test_ui_guard.py` 5 用例；**358 passed + 1 skipped**；README §9、CHANGELOG 同步。

## v0.1.38

### 修复（CLI 必需列「存在但整列无有效数值」不再静默输出 0 损失 / 假指标）
- **症状（实测）**：必需列在表头存在、但整列 NaN 时，v0.1.37 的列名校验会通过 → `analyze` exit 0：
  风电 `power_kw` 全 NaN → `{"records":50,"loss_kwh":0.0,"unknown_loss_rows":50,...}`（被误读成「零损失」）；
  `wind_speed` 全 NaN → 仍报出 f1/precision（无有效输入却给分）；`report` 同样生成空报告并 exit 0。
- **根因**：`validate_schema` 只查列名，不查有效值；`clean_frame` 把全 NaN / 全脏值 / 全越限列洗成「看起来正常的表」，
  下游按全 NaN 算出零损失/空曲线，给出「JSON 成功」的假结果。
- **修法**：`_read_input` 在 `clean_frame` 后按 `io_utils.REQUIRED_COLS`（除 `timestamp`）统计 `notna().sum()`，
  任一必需列 **整列有效值为 0** 即抛 `ValueError(f"必需列无有效数值：{...}")`，复用 `main()` 的 `try/except` → exit 2 + 错误 JSON。
  不改核心口径、不改判定阈值；仅「整列全空」才失败，**少量缺测/partial-year 仍正常分析**。
- **修后**：缺有效值的 `power_kw` / `wind_speed` / `poa` / `ac_power_kw` 均 **exit 2**、不产出结果 JSON / 报告文件；
  完整有效列行为逐项不变；少量 NaN（前 5 行缺测）仍 exit 0、`records` 不变。
- 新增 `tests/test_cli.py` 5 用例（wind power_kw 全 NaN、wind_speed 全 NaN、pv poa 全 NaN、report 全 NaN 不产文件、少量 NaN 回归）；**353 passed + 1 skipped**。

## v0.1.37

### 修复（CLI `analyze` / `report` 缺必需列时不再「成功退出 + 全 0 假结果」）
- **症状（实测）**：200 h 风电 CSV 去掉 `power_kw` 后 `python -m src.cli analyze --kind wind --csv ...` 仍 **exit 0**，
  输出 `{"f1":0.0,"precision":0.0,"recall":0.0,"macro_f1":0.1838,"eval_available":true,"loss_kwh":0.0,"degraded":["power_kw"]}`；
  `report` 同样会生成一套空报告并 exit 0。用户看到的是「JSON 成功 + 全是 0」而非「缺必需列，无法分析」。
- **根因**：`src/cli.py::_read_input` 只做 `read_csv_robust → clean_frame`，**未调用 `validate_schema`**；
  缺列在清洗后由下游静默降级，缺少「必需列」这一前置阻断（看板侧有 `ui_guard.check_analysis_inputs` 阻断，CLI 没有）。
- **修法**：`_read_input` 读取后先 `io_utils.validate_schema(raw, kind)`，有缺失抛 `ValueError(f"缺少必需列：{...}")`；
  由 `main()` 既有 `try/except` 转成 `{"status":"error",...}` + exit 2。复用现有校验函数，不另写必需列判断。
- **修后**：缺 `power_kw` / `poa` / `ac_power_kw` 时均 **exit 2**，输出 `{"status":"error","error":"ValueError: 缺少必需列：<列名>"}`，
  **不打印** f1/loss 结果、**不写出** summary/anomaly/html 报告文件。正常 CSV 行为不变（`records`、`f1`、`loss_kwh`、`degraded` 等字段逐项一致）。
- 新增 `tests/test_cli.py` 5 用例（wind 缺列、pv 缺列、缺列无结果 JSON、report 缺列不产文件、正常 CSV 回归）；**348 passed + 1 skipped**。
- 未改任何阈值/常数与检测逻辑。

## v0.1.36

### 修复（跨平台确定性：风速-转速一致性插值对重复 rpm 的顺序依赖；本次经授权改动了 `src/anomaly.py` 的 `_interp_curve`）
- **症状**：同一提交 `dc2f6fb`、同一锁定依赖，Windows 本地 338 passed，GitHub Actions（ubuntu-latest）CI run 52100028277
  在 `Tests` 失败 2 项：`test_docs_consistency::test_readme_metrics_match_real_computation`（风电实算
  `[0.9915, 0.9726, 0.9819, 0.9704]` vs README `[0.9915, 0.9734, 0.9823, 0.9712]`）与
  `test_missing_columns::test_with_rpm_labels_unchanged`（drift 召回 0.7943 vs 0.80）。
- **根因**：`anomaly._interp_curve` 直接 `np.argsort(x_ref)` 后 `np.interp`。参考 x=`rotor_rpm` 有大量重复值
  （满发 15.0 rpm 533 个点），`np.argsort` 默认对相等元素的相对顺序不保证跨平台一致 → 同一 rpm 在不同平台插到不同 ws →
  `ws_resid` 不同 → 3 条样本（2023-08-13 20:00 等）的漂移标签翻转（Win 151 vs Linux 150 条 sensor_drift）。
- **修法**：同一 x 的多个 y 先取均值（忽略 NaN），再以唯一升序 x 线性插值 → 结果与参考点顺序/平台无关。不改阈值、不改判据。
- **修后**：Windows 与 Linux（WSL Ubuntu + 锁定依赖）均为 F1 **0.9823** / drift 召回 **0.80** / normal→drift 11 / sensor_drift 151；
  与 v0.1.35 之前数值一致。新增 `tests/test_cross_platform_determinism.py` 5 用例；本地 **343 passed + 1 skipped**、Linux 同。
- 说明：Linux 复现环境里 `test_docker_build_optional` 因 WSL 内 docker CLI 挂起未纳入本地验证（GitHub CI 上该测试此前为 skip）。
- **发布流程**：此前用户要求「打 tag 和发 release」因 CI failure 暂停；本修复让 CI 变绿后再继续。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.35

### 修复（光伏缺 `inverter_status` 时损失基准 `PR_design` 把缺失当「全部正常」；本次经授权改动了 `src/loss_econ.py`）
- **缺陷（实测，seed=42 全年）**：`compute_pv_loss` 缺 `inverter_status` 时 `status=zeros` → `normal_day` = 全部白天样本
  （含限电/欠性能/停机）→ `PR_design` 从正常白天中位 **0.9128** 变成全白天中位 **0.9057** → 总损失 **161,330.9→152,391.2（−5.5%）**，且无降级标记。
- **修法**：缺 `inverter_status` 时用**预测为 normal 的白天样本** PR 中位作降级基准（`pred_label` 来自检测，不读 `true_label`）；
  预测 normal 白天样本 ≤5 时退回默认 0.8（不变）。返回 loss DataFrame `attrs["degraded"]=["inverter_status"]`；
  pipeline 把 `loss_df.attrs["degraded"]` 并入统一 `degraded` / KPI `诊断降级字段`（与 anomaly 标记去重）。
- **修后（缺状态码全年）**：`PR_design` **0.9155**（预测 normal 的白天点 3548 个）、总损失 **164,746.3**（完整列 161,330.9，差 2.1%；修前 −5.5%）；
  无 `pred_label` 时退回全部白天样本（旧行为，安全不崩）。有 `inverter_status` 时逐项不变（161,330.9）；检测 F1 不变（缺状态码仍 0.5199）。
- 新增 `tests/test_pv_loss_design_degraded.py` 10 用例；**338 passed + 1 skipped**；FORMULAS §4「缺 inverter_status 时的 PR_design 降级口径」；README §9 同步。
- 未改阈值/常数与检测逻辑。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.34

### 修复（风电缺 `status` 列时把限电/欠性能/停机样本纳入功率曲线拟合；本次经授权改动了 `src/wind_model.py`）
- **缺陷（实测，seed=42 全年）**：`filter_operating` 只在 `status` 列存在时按 `status==0` 过滤；缺 `status` 时钟该过滤被跳过，
  约 876 条限电/欠性能/停机样本全部进入分箱中位数 → 曲线在若干风速箱被压偏（`max |Δ|` **20.9 kW**）、R² 0.9694→**0.9263**，且无降级标记。
- **修法**：新增 `wind_model.fit_robust_curve(df)` —— 先用全部功率>0 样本拟合，再按残差 `resid < −k·P_rated`（k=`DRIFT_UNDERPERF_RATIO`=0.15，与欠性能判据同源）
  迭代筛掉显著偏低点（最多 3 轮；筛空则保留上一轮）。缺 status 时 `evaluate_wind` 走稳健拟合 + 内点重拟分箱表；有 status 时逐行不变。
  返回 `degraded=["status"]`；`summary` 新增 `曲线拟合样本数`；R²（缺 status 时）在内点上计算并在口径中说明。
- **修后（缺 status 全年）**：R² **0.9946**、内点 7066 / 7385；与完整列曲线 `max |Δ|` **4.47 kW**、`mean |Δ|` 0.73；
  损失 491,822.5→**504,686 kWh**（完整列 505,553）；F1 仍 0.6133（缺状态码的限电/欠绩效判据不可用，是既有降级边界）。
- **有 status 时**：曲线/CF/F1/损失逐项不变（R² 0.9694、F1 0.9823、505,553.0 kWh）；`degraded=[]`。不依赖 `true_label`。
- 新增 `tests/test_missing_status_curve.py` 12 用例；**328 passed + 1 skipped**；FORMULAS §1.10；README §9 同步。
- 未改任何阈值/常数（复用 `DRIFT_UNDERPERF_RATIO`）；`ffill`/`zero` 等无关路径未动。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.33

### 修复（PR 温度灵敏度不可得时返回全 0；本次经授权改动了 `src/pv_model.py`）
- **缺陷**：`pv_model.pr_temp_sensitivity` 在缺 `module_temp` / `poa`、空输入、全夜间或全 NaN 时返回
  `{"gamma_-0.003": 0.0, ..., "spread_pp": 0.0, "n_samples": 0}` 全 0 字典；看板 Tab3 的 `if sens:` 对非空 dict 恒真，
  会把「PR 温度灵敏度 0.00 百分点 / 期望PR 0.0000」当正常结果展示，与「实测灵敏度确实为 0」无法区分。
- **修法**：不可得 → `gamma_*` 与 `spread_pp` 为 `None`、`n_samples=0`、`delta_pp_vs_base={}`、`available=False`；
  可用时数值不变并带 `available=True`。看板 Tab3 仅在 `available` 时显示该 KPI，否则 `st.info` 提示「不可得（缺 module_temp/poa 或白天样本不足）」。
- **可用值不变（seed=42 全年）**：γ −0.003→0.9027、−0.004→0.8899、−0.005→0.8772，spread 2.543 百分点，n_samples 3890。
- **测试口径调整**：`tests/test_pr_sensitivity.py::test_sensitivity_empty` 原断言 `spread_pp == 0.0`，按修复后的正确行为改为 `None`；
  同文件补充缺 module_temp / 缺 poa / 全夜间 / 全 NaN / 文本列 / 部分 NaN 等 12 用例。**316 passed + 1 skipped**。
- 同步 FORMULAS §2.6、README §9、CHANGELOG；未改主 PR 口径与任何阈值。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.32

### 修复（缺失值处理：长缺口线性插值伪造数据、未知损失被当成 0 或 100%；本次经授权改动了 `io_utils.py` / `loss_econ.py`）
- **缺陷（实测，seed=42）**：`io_utils.fill_missing` 对整列线性插值并两端外推。2000 h 风电样本中 `power_kw` 缺 10 h
  （index 10..19）被填成 1263→1037 kW 的直线斜坡，插入功率曲线拟合与残差后 296 条异常→**1311 条**、
  总损失 **158,017→1,358,862 kWh（约 8.6 倍）**。若不插值直接算：actual=0 → loss=theo（100% 虚高）。
  全 NaN AC 的光伏样本损失被算成 47,882 kWh。
- **修法**：`fill_missing(..., max_gap=2)` 只填**连续内部缺口 ≤2** 的 NaN；更长缺口 / 首尾缺口保留 NaN（未知，不猜）；
  `max_gap=None` 恢复旧行为。`loss_econ._finalize`：theo 或 actual 缺失 → `loss_kwh`/`loss_yuan` = NaN（不可得，不是 0）；
  `loss_summary` 求和跳过 NaN，新增 `未知损失行数`，损失率分母只取损失已知行的理论电量。
- **修后**：2000 h + 10 h 缺口 → 总损失 157,633.3（基线 158,017.8）、异常 296（=基线）、F1 0.9732（=基线）、未知损失行数 10；
  光伏 500 h + 10 h AC 缺口 → 4,123.8（基线 4,202.2）；全 NaN AC → 总损失 0、未知行数 50。
  ≤2 h 短缺口仍插值；**完整无缺失全年数据与基线逐项一致**（风电 F1 0.9823 / 505,553.0 kWh；光伏 F1 0.9630 / 161,330.9 kWh）。
- 可见性：pipeline 结果 `unknown_loss_rows`、`loss_summary["未知损失行数"]`、CLI JSON 同名字段、看板 Tab5 `st.warning`。
- 新增 `tests/test_missing_gap.py` 13 用例；**309 passed + 1 skipped**；FORMULAS §6.2；README §9 同步。
- **未改** `ffill` / `zero` 两种填充方法的行为；未改异常判定阈值与检测逻辑。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.31

### 修复（无 true_label 时离线评估指标被写成 0.0，实为「未计算」）
- **缺陷**：上传真实 SCADA 数据通常没有 `true_label`，`metrics.evaluate_detection` 返回空 dict，
  `pipeline` 却用 `.get("f1", 0.0)` 把 KPI `二分类F1`/`多分类MacroF1` 写成 0.0；HTML 简报输出「二分类 F1：0.0000」；
  看板 Tab4 KPI 显示 0.000；CLI `analyze` 输出 `f1=0.0`。这些看起来像「模型很差」，实为「没算（无真值）」。
- **修法**：汇总/展示层统一区分「不可得」与「零分」——
  - `pipeline` 结果新增 `eval_available: bool`，无真值时 KPI `二分类F1`/`多分类MacroF1` 为 `None`，新增 KPI `离线评估`（可用/不可得（缺 true_label））；
  - CLI `analyze` JSON：无真值时 `f1/precision/recall/macro_f1` 为 `null`，新增 `eval_available`；
  - 看板 Tab4：无真值时 KPI 显示「不可得」+ `st.info` 提示，不再显示 0.000；
  - HTML 简报：「二、异常检测评估」小节显示「不可得」+ 缺 true_label 说明，KPI 里 `None` 显示为「不可得」而非 `None`。
- **不变**：有 true_label 时数值与之前完全一致；无真值时预测/损失/可恢复损失照常计算；底层 `metrics` 的「空输入 f1=0.0」口径未动（仅展示层区分）。
- 新增 `tests/test_no_label_metrics.py` 10 用例；**296 passed + 1 skipped**；FORMULAS §3.6；README §9 同步。
- 本次未改核心口径文件（pipeline/cli/report/ui_tabs 为编排与展示层）。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.30

### 修复（光伏缺 dc_power_kw 时逆变器效率静默报 0.0；本次经授权改动了 `src/pv_model.py`）
- **缺陷**：`pv_model.evaluate_pv` 在缺 `dc_power_kw`（`inv_eff` 列不存在/全 NaN）时 `summary["逆变器效率均值"] = 0.0`，
  看板 KPI 显示「逆变器效率 0.0」，看起来像效率 0%，实为不可得。完整列实测 0.9168。
- **修法**：缺 `dc_power_kw` 列 → `逆变器效率均值 = None`，返回字典 `degraded = ["dc_power_kw"]`；
  「列存在但全夜间无有效值 / 全 NaN」仍为 0.0（既有回归测试锁定），不误报为缺列。
  看板光伏 KPI 对 None 显示「不可得（缺 dc_power_kw）」；pipeline 把 `evaluate_pv["degraded"]` 并入 `degraded` 与 KPI `诊断降级字段`（去重）。
- **边界**：`low_pr_diagnosis` 缺 dc 时 `inv_eff_median` 为 None、cause 与完整列一致（14 天）——已用测试锁定。
- 新增 `tests/test_pv_degraded_efficiency.py` 8 用例；**286 passed + 1 skipped**；FORMULAS §2.3 补缺列口径。
- 正常路径逆变器效率计算、PR/损失与全部阈值不变；风电 F1 0.9823 / 光伏 F1 0.9630。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.29

### 修复（容量因子差距在非全年数据上小时数口径错误，本次经授权改动了 `src/wind_model.py`）
- **缺陷**：`capacity_factor_gap` 的 `hours` 默认写死 8760，但 `cf_actual` 的分母却是实测功率点数。
  上传数据通常不足一年：300 h 数据实际 CF **0.0116**（正确 0.3392，差 29 倍）、gap **0.3626**（正确 0.0350）、
  gap_ratio 0.969（正确 0.0935），与同页 `summary["容量因子"]=0.3392` 自相矛盾；1000/2000/4000 h 同样被低估。
- **修法**：`hours: float | None = None` —— 默认时实际 CF 分母取数据实际有效功率点数；理论 CF 仍按 8760 h 年化
  （归一化后对 hours 不敏感）。显式传 `hours=` 时保持调用者语义（向后兼容）。
- **修后**（seed=42）：300 h → CF 0.3392 / gap 0.0350 / ratio 0.0935；1000 h → 0.3425 / 0.0411 / 0.1072；
  2000 h → 0.3283 / 0.0438 / 0.1177；**全年 8760 行三指标与修复前逐位一致**（0.2901 / 0.2556 / 0.0345，ratio 0.1190）。
  恒等式 `容量因子差距 == 理论容量因子 − 容量因子` 在各窗口均成立。
- 新增 `tests/test_cf_gap_partial.py` 10 用例；**278 passed + 1 skipped**；FORMULAS §1.7 补小时数口径。
- `evaluate_wind.summary` 的 `容量因子` 口径未动，只修 `capacity_factor_gap` 的小时数默认值。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.28

### 修复（光伏缺可选诊断列静默误报，本轮经用户授权；本次经授权改动了 `src/anomaly.py`）
- **缺陷（全年 seed=42 实测）**：缺 `dc_power_kw` 时 `dc` 被当 0 → `dc_yield=0` → 温度归一化产额判据对正常白天样本全量误报
  （normal→drift **3312**、P 0.2703 / F1 0.4193）；缺 `module_temp` 时退回未温度归一化产额（normal→drift **120**、F1 0.9194）。
- **修法**：缺 `dc_power_kw` 时温度归一化产额漂移判据与逆变器效率判据显式跳过，欠性能基准改用正常白天 PR 中位；
  缺 `module_temp` 时产额判据不可得 → 只保留 GHI 超晴空判据（不拿未归一化产额凑）；缺 `inverter_status` 时状态码判据跳过
  （不再把缺失当「状态正常」）；缺 `ghi` 时 GHI 判据跳过（原有）。IsolationForest 仅用可用维度；
  降级模式（缺 dc 或 module_temp）未知异常兜底阈值 0.85→0.95，消除 15 条正常高辐照样本被误判为欠性能。
- **修后（缺 dc_power_kw）**：normal 误报 **0**、P **1.000**、F1 **0.9429**、drift 召回 0.1086（仅剩 GHI 判据 19 条全为真漂移）、underperform 召回 1.0；
  **缺 module_temp**：normal 误报 **0**、F1 **0.9536**；缺 `inverter_status`：限电/降容召回 0、F1 0.5199（真实能力边界）。
- **完整列行为不变**：P 0.9967 / F1 0.9630 / drift 召回 0.480 / normal→drift 0；`attrs["degraded"]` 为空。
- 新增 `tests/test_missing_columns_pv.py` 14 用例；**268 passed + 1 skipped**；`docs/FORMULAS.md` §3.5；README §9 同步。
- 未改异常判定阈值（config 常数不变），仅改缺列时的降级分支。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.27

### 修复（缺可选诊断列静默过度诊断，本轮经用户授权；本次经授权改动了 `src/anomaly.py`）
- **根因**：`anomaly._col` 缺列返回全 0 → `rotor_rpm` 缺失被当成「转速=0」，掩蔽式漂移与停机规则的转速分支
  对「正常 + 风速≥切入 + 功率≈0」的近切入样本全量触发。实测 2000 h 子集缺 `rotor_rpm` 时 normal→drift 误报 **6→83**、
  F1 0.9823→0.9714；缺 `status` 时把缺失当「状态正常」，F1 0.9823→0.6133。
- **修法**：缺 `rotor_rpm` 时显式跳过「掩蔽式漂移」「ws_resid 一致性漂移」「停机转速分支」，保留功率残差类判据；
  缺 `status` 时掩蔽式漂移（前提 `status==NORMAL` 不可验证）与状态码依赖判据跳过；IsolationForest 缺 rpm 时只用 4 个可用维度。
  **有完整列时行为逐行不变**（F1 0.9823 / drift 召回 0.800 / normal→drift 11）。
- **修后全年（缺 `rotor_rpm`）**：precision 1.000、F1 0.9714、drift 召回 0.5829、normal→drift 0、停机数不变。
- **降级可见（不静默）**：`detect_wind` 结果 `attrs["degraded"]` 列缺失列名；`pipeline` 输出键 `degraded` 与 KPI `诊断降级字段`；
  CLI `analyze` JSON 增 `degraded`；看板 Tab1/Tab4 `st.warning`；HTML 简报顶部 `诊断降级` 提示块（`ReportInputs.degraded`）。
- 新增 `tests/test_missing_columns.py` 13 用例；**254 passed + 1 skipped**；`docs/FORMULAS.md` §3.4；README §9 已知局限重写。
- 未改任何阈值/常数；完整列指标与损失不变。光伏缺 `dc_power_kw` / `module_temp` 的同类问题仍在，见 NEXT_PROMPT。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.26

### 修复（工程化门禁，三轮更新第 3 轮）
- **Dockerfile 不再静默吞错**：`RUN python -m src.synth_data || true` → `RUN python -m src.synth_data`（生成失败即使构建失败）。
- **镜像 Python 版本与依赖对齐**：`FROM python:3.11-slim` → `python:3.12-slim`——锁定的 numpy 2.5.5 / scipy 1.18.1 /
  scikit-learn 1.10.0 声明 `Requires-Python >=3.12`，旧镜像在 `pip install` 阶段就会失败（真实工程缺陷）；
  `scripts/setup.bat` 的版本门槛同步 3.11→3.12，两处一致。
- **新增 GitHub Actions CI**（`.github/workflows/ci.yml`）：push main / PR 触发，Python 3.12 + 锁版本依赖，
  依次 compileall → `scripts/check_encoding.py` → `pytest -q`，各步骤不吞失败（未替用户推送，远端实际状态待首次推送确认）。
- **新增 `scripts/check_encoding.py`**：读取仓库文本，校验 UTF-8 且无 `\ufffd` / 私用区字符，失败退出码 1（纯标准库、ASCII 输出）。
- 新增 `tests/test_engineering_gates.py` 13 用例：Dockerfile 无 `|| true`、镜像 Python 满足每一条锁版本包的
  Requires-Python 下限、setup.bat 同口径、CI YAML 可解析/触发/步骤/不吞失败、编码脚本正反例。更新 `test_packaging.py` 版本断言。
- **总数 241 passed + 1 skipped**；README 新增 §10.2 CI 小节、Docker 小节同步；`docs/FORMULAS.md` 无需改动（未改公式/常数）。
- 说明：本机无 Docker、未 push，`docker build` 与远端 CI 未实际执行，仅静态/子进程校验通过。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.25

### 修复（文档与口径一致性，三轮更新第 2 轮）
- **README §7 指标表与代码对齐**：此前光伏行仍是 v0.1.11 之前的旧数（P 0.959 / R 0.925 / F1 0.942 / Macro 0.899，
  drift 召回 0.44、normal 0.98）；现改为当前真实计算 P 0.9967 / R 0.9315 / F1 0.9630 / Macro 0.9273，
  各类召回 normal 0.9995、sensor_drift 0.48。风电表补足 4 位小数。
- **README 过期表述**：目录树「70 用例」→ 当前 228 passed + 1 skipped；「六页签」「165+ 用例」→ 五页签 / 228 passed。
- **PR 对标偏差表补口径**：新增「逐小时·仅正常状态（3400 h，0.0252 / 0.0619 / 0.2433）」一行，
  并标明 3890 h 是 `compare_pr` 原表（全部状态，含故障样本），`reports/pv_pr_deviation.csv` 是日聚合明细。
- **docs/FORMULAS.md 章节号去重**：风电原有两个 §1.6（Weibull、残差）与乱序的 §1.5，重排为
  §1.8 功率曲线拟合优度 R²、§1.9 残差；`wind_model.py::bin_quality` docstring 引用 §1.5 → §1.4.1（实际章节）。
- 新增 `tests/test_docs_consistency.py` 9 用例：重跑全年指标与 README 表逐格比对、页签数、FORMULAS 编号唯一与引用一致、
  CHANGELOG/版本同步。**228 passed + 1 skipped**。
- 未改任何计算逻辑。

### 指标（seed=42，未回归）
- 风电 F1 0.9823 / 损失 505,553.0 kWh；光伏 F1 0.9630 / 损失 161,330.9 kWh。

## v0.1.24

### 修复（数据清洗鲁棒性，三轮更新第 1 轮）
- **脏数值不再崩溃**：`io_utils.clean_frame` 对测量列统一 `pd.to_numeric(errors="coerce")`；
  此前字符串数字/非法文本（`"bad"`、`"--"`）在越限比较时抛 `TypeError: Invalid comparison between dtype=str and float`。
  非法值置 `NaN` 并计入新字段 `QualitySummary.n_invalid_numeric`，不静默当 0。
- **无效时间行显式计数**：新增 `QualitySummary.n_invalid_time`，时间无效被剔除的行数可见（此前静默丢行）。
  时间解析改为 `format="mixed"`，同列混用 `-` / `/` 格式也能逐条解析。
- **文件路径读取补齐分隔符嗅探**：`read_csv_robust(path)` 此前直接 `pd.read_csv`，分号/制表符分隔文件被读成单列；
  现三条入口（路径/bytes/文件对象）统一「读字节 → 解码 → 嗅探分隔符」。
- 质量摘要 `as_dict()` 与 `report.quality_csv_frame()` 新增「时间无效行」「数值无效置NaN数」两行（旧键不变）。
- 新增 `tests/test_clean_robustness.py` 11 用例，**219 passed + 1 skipped**；`docs/FORMULAS.md` §6 / §6.1。
- 未触碰核心诊断/评估口径文件，检测指标与损失不变。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.23

### 新增（光伏 PR 温度系数灵敏度）
- 新增 `pv_model.pr_temp_sensitivity(df)`：用 γ=−0.003/−0.004/−0.005 三档计算白天 POA 加权期望 PR，
  输出 `gamma_*` 三档、`delta_pp_vs_base`（百分点差）、`spread_pp`（极差）、`n_samples`。
- `pipeline` 增 `pr_sensitivity`；看板 Tab3 增「PR 温度灵敏度」KPI。
- 实测全年合成数据：期望 PR −0.003→0.9027、−0.004→0.8899、−0.005→0.8772，spread≈2.54 百分点；
  单调性成立（γ 越负 PR 越低）。
- 新增 `tests/test_pr_sensitivity.py` 5 用例，**208 passed + 1 skipped**；`docs/FORMULAS.md` §2.6。
- **只做离线灵敏度，不改 `analytical_pr` 主口径**（不影响 v0.1.7 偏差基线）。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.22

### 新增（误报/漏报诊断面板）
- 新增 `anomaly.attribution_frame(attr)`：把 `attribution_summary` 结果转为「类别/TP/FP/FN/召回率/精确率」表。
- `pipeline` 统一字典增 `attribution`（= `anomaly.attribution_summary(df)`，**true_label 仅离线评估对照**）。
- 看板 Tab4 增「误报/漏报诊断」表（无真值时提示"跳过"）；HTML 简报「异常检测评估」增按类 TP/FP/FN 表
  （`ReportInputs.attribution_frame`）。
- 新增 `tests/test_attribution_panel.py` 5 用例，**203 passed + 1 skipped**；`docs/FORMULAS.md` §3 补口径。
- **红线遵守**：attribution 只用 true_label 作离线对照，未回流为检测特征；无 true_label 时面板安全跳过。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.21

### 新增（Weibull 理论容量因子对标）
- 新增 `wind_model.capacity_factor_gap(speed, actual_power)`：理论容量因子（Weibull 积分）vs 实际容量因子，
  输出 `cf_theoretical/cf_actual/gap/gap_ratio`；实际 ≤ 理论，gap 即损失能量占比。
- `evaluate_wind.summary` 增 `理论容量因子` / `容量因子差距`（向后兼容）；看板 Tab2 增显示。
- 内部重构 `weibull_theoretical_energy` → `_weibull_energy_impl`，行为不变（quad vs 网格一致性回归通过）。
- 实测：理论 CF≈0.290、实际 CF≈0.256、gap≈0.0345（≈11.9%，与损失率同量级，合理）。
- 新增 `tests/test_cf_gap.py` 6 用例，**198 passed + 1 skipped**；`docs/FORMULAS.md` §1.7。
- **说明**：本轮原计划做「限电功率平坦截断佐证」，但合成数据限电为随机 cap 而非平坦平台
  （383 个不同功率值），平坦检测在此数据上收益极低且易伤 precision，故按"不为指标硬凑"纪律改做本目标。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.20

### 重构（报告参数收敛为 dataclass，向后兼容）
- 新增 `report.ReportInputs` dataclass：收敛 `export_html_report` / `export_all` 的众多可选参数
  （kpis/metrics/loss_summary/anomaly_by_cat/monthly_loss/low_pr/quality/data_quality/recoverable/chart_html/kind）。
- `export_html_report` / `export_all` 支持 `inputs=ReportInputs(...)`；**旧式关键字/位置参数完全兼容**
  （内部转 dataclass），既有导出测试全部通过、未改断言。
- `cli.py` / `ui_tabs.py` 调用点改用 dataclass。
- 新增 `tests/test_report_dataclass.py` 5 用例，**192 passed + 1 skipped**。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh；HTML 结构不变。

## v0.1.19

### 新增（可恢复损失拆分）
- 新增 `loss_econ.recoverable_loss(df_loss)`：按可控性拆分损失——限电（外部不可控）vs
  欠性能/传感器漂移（内部可修复）；输出 `recoverable_kwh / recoverable_yuan`（=欠性能+漂移）。
- `pipeline` 统一字典增 `recoverable`；看板 Tab5 增「可恢复损失」KPI 组；
  HTML 简报「损失与经济」增可恢复损失摘要。
- 断言：四类（限电/欠性能/漂移/其他）电量之和 = 总损失（误差<1%）；可恢复 ≤ 总损失。
- 新增 `tests/test_recoverable.py` 6 用例，**187 passed + 1 skipped**；`docs/FORMULAS.md` §4.2。

### 指标（seed=42，未回归）
- 风电总损失 505,553.0 kWh（可恢复约 205,305 kWh）；光伏总损失 161,330.9 kWh。

## v0.1.18

### 新增（CLI 命令行入口）
- 新增 `src/cli.py`（argparse，仅标准库）：`synth` / `analyze` / `report` 三个子命令。
  - `synth --kind wind|pv|all --hours N --out DIR`
  - `analyze --kind wind|pv --csv PATH [--price P]` 打印 JSON（f1/precision/recall/loss）
  - `report --kind wind|pv --csv PATH --out DIR [--price P]` 调 pipeline + export_all 导出
- **复用 `pipeline`/`report`，不复制业务口径**；错误时返回退出码 2 并输出 JSON 错误。
- 新增 `tests/test_cli.py` 5 用例，**181 passed + 1 skipped**；README 补 CLI 用法。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.17

### 新增（看板异常诊断补强）
- 新增 `metrics.anomaly_by_month(detected)`：按 `pred_label` × 月份统计异常计数（含 normal），
  各列求和等于参与统计的记录数；无 pred_label/timestamp 返回空表（不报错）。
- 看板 Tab4 增「异常按类别×月汇总」表 + 「下载异常清单 CSV」按钮。
- 新增 `tests/test_anomaly_month.py` 5 用例，**176 passed + 1 skipped**；`docs/FORMULAS.md` §3.2。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.16

### 工程化（打包与一键启动可用性校验）
- 新增 `tests/test_packaging.py` 6 用例（Dockerfile 指令、.dockerignore、requirements 锁定版本、
  脚本存在且纯 ASCII、setup.bat 版本检查、入口存在；docker 可用时才真构建）。
- **修复真实问题**：`scripts/*.bat` 原含中文，违反「.bat 必须纯 ASCII」规则（cmd 按 GBK 解析会断行），
  已全部改写为纯 ASCII；`setup.bat` 增 Python≥3.11 版本检查。
- README 增「Docker 运行」小节与更新交付物契约表。
- **171 passed + 1 skipped**（skipped=本机无 docker 的实际构建）。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.15

### 新增（数据质量报告）
- 新增 `report.quality_csv_frame(quality)`：把 `QualitySummary` 规整为「指标/值」两列
  （含缺失率逐字段、状态分布、重复/越限，无状态字段时标注"无状态字段"）。
- 新增 `report.export_quality(df, quality, path)`：导出质量报告 CSV。
- 新增 `report.quality_html(quality)`：HTML 数据质量片段；简报增「一之二、数据质量」小节。
- 新增 `export_html_report(..., data_quality=None)` / `export_all(..., data_quality=None)` 参数
  （与既有 `quality`=风机质量 dict 区分，避免语义冲突）。
- 看板 Tab1 / Tab6 增「数据质量报告 CSV」下载。
- 新增 `tests/test_quality_report.py` 6 用例，**165 全绿**；`docs/FORMULAS.md` §5 补说明。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.14

### 新增（报告导出集成诊断能力）
- `report.export_all` 新增可选 `low_pr` / `quality` 参数：光伏自动导出 `low_pr_<kind>.csv`。
- `report.export_html_report` 新增「六、风机质量与风资源」（Weibull k/c、分箱覆盖率）与
  「七、低 PR 日诊断」小节；无对应数据时给占位，不崩、不 KeyError。
- 新增 `_export_df_csv` 通用导出辅助。
- 新增 `tests/test_report_integration.py` 5 个用例，**159 全绿**；`docs/FORMULAS.md` §5 补说明。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.13

### 新增（风电 Weibull 风速分布与风资源评估）
- 新增 `wind_model.fit_weibull(speed)`：MLE 估计 Weibull `k`/`c`（矩估计回退），返回 `{k,c,mean,n}`。
- 新增 `wind_model.wind_power_density(speed, ρ=1.225)`：风功率密度 ½ρE[v³]（W/m²）。
- 新增 `wind_model.weibull_theoretical_energy(k,c)`：Weibull 积分得年理论电量；
  与密集网格积分偏差 <0.01%（实测 0.0%），证明实现自洽。
- `evaluate_wind.summary` 增 `Weibull_k` / `Weibull_c`（向后兼容）；看板 Tab2 增显示。
- `config.py` 增 `AIR_DENSITY_DEFAULT=1.225`；新增 `tests/test_weibull.py` 8 用例，**154 全绿**；FORMULAS §1.6。
- 实测全年合成数据：k≈1.90、c≈8.53 m/s、风功率密度≈542 W/m²、年理论电量≈5.08 GWh。
- **不改异常检测与损失逻辑**，F1/损失不回归。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.963 / 损失 161,330.9 kWh。

## v0.1.12

### 改进（异常诊断误报控制：光伏温度归一化产额）
- `anomaly.detect_pv` 漂移判据改用**温度归一化产额比** `ratio=dc_yield/(k·derate)`，代替固定
  `dc_yield<0.88·y_base`；新增 `config.PV_DRIFT_YIELD_RATIO=0.90`。
- 效果（全年合成数据，真实计算）：normal→drift 误报 **52→0**；光伏 P 0.959→**0.9967**、
  R 0.9254→**0.9315**、F1 0.9419→**0.9630**、Macro-F1 0.8993→**0.9273**、drift 召回 0.440→**0.480**，
  underperform 召回保持 1.0。
- 新增 `anomaly.attribution_summary`：离线 TP/FP/FN 与分类型 P/R（仅用 true_label 作评估对照）。
- 新增 `tests/test_false_positive.py` 8 个用例，**146 全绿**；`docs/FORMULAS.md` 增 §3.0。

### 指标（seed=42）
- 风电 F1 0.982 / P 0.9915（不变）；光伏 F1 **0.963** / P **0.9967**（提升）；损失不变。

## v0.1.11

### 优化（消除重复计算，结果不变）
- `anomaly.detect_wind(df, ev=None)` 与 `loss_econ.compute_wind_loss(..., ev=None)` 新增可选参数 `ev`，
  可复用已算好的 `wind_model.evaluate_wind` 结果。
- `pipeline.run_wind_pipeline` 传入同一 `ev`：`evaluate_wind` 调用次数 **3 → 1**，理论曲线不再重复拟合。
- 等价性测试保证：传/不传 `ev` 的 `pred_label`、`anomaly_score`、`loss_kwh` 完全一致；
  F1 0.982、损失 505,553.0 kWh 不变。
- 新增 `tests/test_performance.py` 4 个用例（等价性 ×2、去重计数、指标下限），**138 全绿**。
- 说明：光伏侧重复集中在 `IsolationForest`（真实计算，非重复），未强行缓存；风电线曲线拟合重复已消除。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.942 / 损失 161,330.9 kWh。

## v0.1.10

### 新增（光伏低 PR 诊断增强）
- 新增 `pv_model.low_pr_diagnosis(df, threshold=0.7, low_poa=300, low_inv_eff=0.85)`：
  对每个低 PR 日按优先级归因为「逆变器效率低 / 低辐照天气 / 疑似欠性能」，输出
  `date/pr/poa_mean/inv_eff_median/cause`。
- `run_pv_pipeline` 返回字典新增 `low_pr_diag`；看板 Tab3 增「低 PR 日诊断」表与归因统计。
- 实测全年合成数据 14 个低 PR 日（11 疑似欠性能 + 3 低辐照），归因合理。
- 新增 `tests/test_low_pr.py` 7 个用例，**134 全绿**；`docs/FORMULAS.md` 增 §2.5。
- **只诊断不改 PR 计算与 anomaly 判定**，F1/损失不回归。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.942 / 损失 161,330.9 kWh。

## v0.1.9

### 新增（风电分箱质量诊断）
- 新增 `wind_model.bin_quality(bin_table, min_count=10)`：返回 `n_bins` / `empty_bins` /
  `low_count_bins` / `coverage`。覆盖率分母取**功率曲线有效区间 [3,25] m/s**（切入以下天然无
  发电样本，不计入分母），反映功率曲线由样本支撑的覆盖程度。
- `evaluate_wind` 的 summary 新增 `分箱覆盖率` / `低样本箱数` / `空箱数`（向后兼容，旧键不删）。
- 全年合成数据实测：coverage=1.0（44/44 箱有样本）、empty=0、low_count=10（高风速尾部）。
- 看板 Tab2 增「分箱覆盖率 / 低样本箱数 / 空箱数」KPI。
- `config.py` 增 `WIND_BIN_MIN_COUNT=10`；新增 6 测试，**127 全绿**；`docs/FORMULAS.md` 增 §1.4.1。
- **只诊断质量，未改理论曲线算法**，F1/损失不回归。

### 指标（seed=42，未回归）
- 风电 F1 0.982 / 损失 505,553.0 kWh；光伏 F1 0.942 / 损失 161,330.9 kWh。

## v0.1.8

### 新增（看板健壮性与无数据兜底）
- 新增 `src/ui_guard.py`：纯函数 `check_analysis_inputs(df, kind)` / `is_usable(df, kind)`，
  识别空表、缺必需列、无有效时间列（阻断级）与样本过少、时间跨度不足（提示级）。
- `app.py` 主流程接入：阻断问题 `st.error` 提示并停止分析；提示级 `st.warning` 但允许分析；
  `run_analysis` 外包 `try/except`，异常时 `st.error` + `st.exception` 展开，不再整页崩溃。
- 空 CSV / 无关文件上传场景实测：给出明确中文提示、不进入分析、页面不白屏（已验证）。
- `config.py` 新增 `MIN_ROWS_WARN=24` / `MIN_DAYS_WARN=2` 常量，替代魔法数。
- 新增 `tests/test_ui_guard.py` 7 个用例，**121 全绿**（无 warning）。

### 重构（控制单文件行数）
- 将 6 个页签渲染与 UI 辅助从 `app.py` 抽出到 `src/ui_tabs.py`（309 行），
  `app.py` 由 455 行降至 **158 行**，均满足单文件 < 400 行约束。

### 指标（合成数据 seed=42，未回归）
- 风电 F1 0.982 / Macro-F1 0.971；光伏 F1 0.942 / Macro-F1 0.899；损失 505,553 / 161,330.9 kWh；
  PR 日聚合偏差 mean 0.0105 均不变。

## v0.1.7

### 新增（对标验证：光伏 PR 双口径）
- 新增 `src/validate_pv.py`：`compare_pr`（逐时段）、`daily_compare_pr`（日聚合，IEC 61724）、
  `analytical_pr`（独立解析期望 PR，不读 AC）、`deviation_summary`、`export_deviation_csv`。
- 日聚合口径实测（合成数据 365 天）：**mean_abs_diff=0.0105、p95=0.0308、max=0.0476**（<0.02 门限）；
  逐小时口径 mean_abs_diff=0.0722（受 3% 实测噪声放大，仅明细参考）。
- 生成 `reports/pv_pr_deviation.csv`（逐日偏差表）；README 增「8.1 对标验证」偏差表。
- 新增 `tests/test_validate_pv.py` 8 个用例（列结构、ref 独立性、偏差门限、空输入、CSV 导出），**114 全绿**。
- `docs/FORMULAS.md` 新增 §7「光伏 PR 双口径对标」。

### 指标（合成数据 seed=42，未回归）
- 风电 F1 0.982 / Macro-F1 0.971；光伏 F1 0.942 / Macro-F1 0.899；损失 505,553 / 161,330.9 kWh 不变。

## v0.1.6

### 新增（损失经济：月度损失报表）
- 新增 `loss_econ.monthly_loss_report(df_loss)`：按月输出损失电量、损失金额、损失率、**主因类型**；
  固定列 `MONTHLY_REPORT_COLUMNS`，无损失月 `top_category="none"`。
- `pipeline` 统一字典新增 `monthly_report` 键；`report.export_all` / `export_html_report` 增加
  「月度损失报表」小节；看板 Tab5 增加月度损失报表表格与 CSV 下载。
- 月度损失电量之和与总损失一致（实测相对误差约 4e-7，远小于 1% 验收线）。
- 新增 6 个测试（列结构、求和一致性、主因合法、零损月、空输入、HTML 含月度节），**106 全绿**。

### 补齐（工程完整性）
- 新增 `LICENSE`（MIT）；README 增加「交付物与契约」「许可」两节，修正公开仓库无许可证的问题。
- `docs/FORMULAS.md` 新增 4.1「月度损失报表口径」。

### 指标（合成数据 seed=42，未回归）
- 风电 F1 0.982 / Macro-F1 0.971；光伏 F1 0.942 / Macro-F1 0.899；损失 505,553 / 161,330.9 kWh 不变。

## v0.1.5

### 改进（传感器漂移识别，单目标）
- **风电**：新增「掩蔽式漂移」判据——状态正常、功率≈0、测量风速≥切入、转速≈0 判 `sensor_drift`
  （真停机 `status==2` 用状态区分，不误判）。风电 drift 召回 **0.697→0.800**，二分类 F1 **0.9823 不变**，Macro-F1 **0.953→0.971**。
- **光伏**：欠性能 PR 边距 `0.15→0.20`（`PV_UNDER_PR_MARGIN`），减少正常波动误判；光伏二分类 F1 **0.9204→0.9419**、Macro-F1 **0.884→0.899**，drift 召回 0.44→0.44（物理上限约 0.50，见下）。
- 所有异常诊断阈值从硬编码改为 `config.py` 常量（`DRIFT_WS_RESID_MPS` / `DRIFT_UNDERPERF_RATIO` /
  `PV_DRIFT_DCY_RATIO` / `PV_DRIFT_GHI_EXCESS` / `PV_UNDER_PR_MARGIN` / `PV_UNDER_INV_EFF` / `PV_DAY_POA_MIN`），便于调参与追溯。
- 新增 6 个 pytest 用例（掩蔽漂移检出、真停机不误判、阈值常量、光电禁泄漏、全年指标下限），**100 全绿**。
- `docs/FORMULAS.md` 新增 3.1 节：drift 判据公式、阈值假设与**物理可观测上限**说明。

### 关键指标（合成数据 seed=42，真实计算）
| 场站 | 二分类 F1 | Macro-F1 | drift 召回 |
|---|---|---|---|
| 风电 | 0.982（不变） | 0.953→**0.971** | 0.697→**0.800** |
| 光伏 | 0.920→**0.942** | 0.884→**0.899** | 0.440（上限≈0.503） |

> **诚实说明**：光伏 drift 召回无法达到原定 0.60——全年 175 条漂移中 87 条位于夜间（无辐照/无发电信号），
> 属物理不可观测，理论召回上限约 0.503。风电同理受满发区 31 条不可观测样本限制，上限约 0.80（已达成）。

## v0.1.4

### 新增（脏 CSV 健壮读取）
- 新增 `io_utils.read_csv_robust(source)`：自动识别编码（UTF-8 BOM / GBK / GB18030）、
  自动嗅探分隔符（逗号 / 分号 / 制表符），并规范化列名（去首尾空格与 BOM 残留）。
- 新增 `io_utils.apply_column_aliases()` + `COLUMN_ALIASES`：常见中文表头（时间/风速/功率/辐照/组件温度…）
  自动映射为标准英文列名；与已有列冲突时不覆盖。
- 看板 `load_csv_bytes` 改用 `read_csv_robust`，Excel 导出、GBK 中文表头、分号分隔均可直接上传。
- 新增 6 个回归用例，pytest **94 全绿**；读取 8760 行 CSV 约 0.007s，指标与 v0.1.3 完全一致。

### 指标（v0.1.4，合成数据 seed=42）
- 风电：F1 0.982 / Macro-F1 0.953；损失 505,553.0 kWh。
- 光伏：F1 0.920 / Macro-F1 0.884；损失 161,330.9 kWh。

## v0.1.3

### 修复（上传健壮性，功能与指标不变）
- **缺可选列崩溃**：上传只含 `wind_speed/power_kw` 的风电或只含 `poa/ac_power_kw` 的光伏 CSV 时，
  `detect_wind/detect_pv`、`compute_*_loss` 因硬索引 `rotor_rpm`/`ghi`/`dc_power_kw` 抛 `KeyError`。
  改为安全取列（`_col` / `_safe_col`），缺失时降级并跳过对应判据。
- **缺必需列静默清空**：`clean_frame` 遇无 `timestamp` 列时静默清空所有行 →
  改为显式 `ValueError`；新增 `io_utils.validate_schema(df, kind)` 返回缺失必需列。
- **看板上传无友好报错**：`app.load_csv_bytes` 增加 schema 校验；`sidebar` 捕获异常并在侧栏 `st.error` 提示，不再静默出空表。
- `wind_model.evaluate_wind` / `pv_model.evaluate_pv` 缺必要列时返回安全空结果，不抛异常。
- 版本号修正：`__init__.__version__` 由 `0.1.0`（与 CHANGELOG 脱节）对齐到 `0.1.3`。
- 新增 11 个回归用例（缺列/缺时间列/schema 校验），pytest **88 全绿**，异常检测 F1 与损失结果与 v0.1.2 完全一致。

### 指标（v0.1.3，合成数据 seed=42，锁定版本，与 v0.1.2 一致）
- 风电：二分类 F1 0.982，多分类 Macro-F1 0.953；损失 505,553.0 kWh。
- 光伏：二分类 F1 0.920，多分类 Macro-F1 0.884；损失 161,330.9 kWh。

## v0.1.2

### 变更（代码瘦身，功能不变）
- 移除未使用导入：`src/report.py` 的 `numpy`、`app.py` 的 `pv_model/anomaly/loss_econ`。
- 删除确无调用的死代码：`pv_model.theoretical_ac_kwh`、`io_utils.load_csv`、`loss_econ._attribute`、`anomaly.evaluate`、`app.fig_empty`。
- 抽取公共逻辑降低重复：`pipeline._assemble`（风电/光伏汇总裁剪）、`loss_econ._finalize`（损失写回）、`app.kpi_row`（KPI 卡渲染）。
- `report.py` 将 `aggregate_by_category` 提升为模块级导入，去掉函数内局部导入。
- 移除 `tab_overview` / `tab_report` 冗余参数。
- 源码总行数 1882 → 1810（-72 行）；pytest 仍 77 全绿，Streamlit 正常启动，异常检测与损失结果与 v0.1.1 完全一致。

## v0.1.1

### 变更
- **依赖改为项目内安装**：新增项目内虚拟环境 `.venv/`，依赖装在项目目录附近，不再依赖任何外部托管运行时。
- 新增 `scripts/setup.bat`（建 venv + 装依赖 + 生成数据）、`scripts/run_app.bat`（启动看板）、`scripts/py.bat`（在 venv 中执行命令）。
- 新增 `.gitignore`（忽略 `.venv/`）与 `.dockerignore`。
- `requirements.txt` 改为**版本锁定**（pandas 3.1.2 / numpy 2.5.5 / scipy 1.18.1 / scikit-learn 1.10.0 / plotly 7.2.0 / streamlit 1.69.0 / pytest 9.2.0 / PyYAML 6.0.5），保证指标可复现。
- 修复风电 sensor_drift 判定在满发区误报问题（仅在未满发时启用风速-转速不一致判据），F1 由 0.913 提升至 0.982。
- 适配 pandas 3.x，使用 `day_of_year` 替代弃用的 `dayofyear`，消除警告。

### 指标（v0.1.1，built-in 合成数据 seed=42，锁定版本）
- 风电：二分类 F1 0.982，多分类 Macro-F1 0.953。
- 光伏：二分类 F1 0.920，多分类 Macro-F1 0.884。

## v0.1.0

### 新增
- 项目骨架：`src/`、`tests/`、`data/`、`docs/` 完整目录与配置模块 `config.py`。
- 合成数据生成器 `synth_data.py`：固定随机种子，风电/光伏逐小时 8760 条，含 5 类故障注入（curtailment / shutdown / underperform / sensor_drift），命令行 `python -m src.synth_data`。
- 数据清洗 `io_utils.py`：时间解析、排序去重、物理越限置 NaN、缺失插值、质量摘要。
- 风电评估 `wind_model.py`：IEC 0.5 m/s 分箱、理论功率曲线、残差、容量因子、等效满发小时、R²。
- 光伏评估 `pv_model.py`：参考发电量、PR、日/月 PR、逆变器效率、低 PR 时段。
- 异常诊断 `anomaly.py`：规则 + IsolationForest 混合，输出 `pred_label` 与 `anomaly_score`，不使用 `true_label` 作为特征。
- 损失经济 `loss_econ.py`：非负损失电量、按类型归因、电价折算、日/月汇总。
- 报告导出 `report.py`：汇总 CSV、异常清单 CSV、HTML 简报（含免责声明）。
- 端到端编排 `pipeline.py`。
- Streamlit 看板 `app.py`：六个页签（数据概览 / 风电或光伏评估 / 异常诊断 / 损失经济 / 报告导出），plotly 图表，缓存与一键合成数据。
- 测试套件 `tests/`：70 个用例，全部通过。
- 文档：`README.md`、`docs/FORMULAS.md`、`AGENTS.md`、`Dockerfile`。

### 指标（内置合成数据 seed=42）
- 风电：二分类 F1 0.955，多分类 Macro-F1 0.922。
- 光伏：二分类 F1 0.920，多分类 Macro-F1 0.884。

### 已知局限
- 合成数据非真实 SCADA；未做精细尾流/POA 模型；未使用深度学习；电价口径简化。
