# PROJECT_STATE — 项目当前状态（交接用）

> 更新于本轮迭代结束时。**易腐烂字段（HEAD / 用例数）交接前请用命令重新核对。**
> 核对命令：`git log --oneline -1`、`.venv\Scripts\python.exe -m pytest -q`

## 1. 项目定位

《新能源场站 SCADA 性能评估与异常诊断平台》：风光 SCADA 数据接入清洗 → 风电 IEC 分箱性能评估 →
光伏 PR 评估 → 异常诊断（规则 + IsolationForest）→ 损失与经济 → Streamlit 五页签看板 + 报告导出。
合成数据演示 / 售前估算口径，不构成运行考核依据。

## 2. 当前状态

| 项 | 值 |
|---|---|
| 版本 | `0.1.39`（`src/__init__.py::__version__`） |
| 分支 | `main`（本地提交，未 push）；上一发布版 tag `v0.1.36` 已发布 GitHub Release（2026-12-27） |
| 测试 | **358 passed + 1 skipped**（skip=无 docker 的实际构建），`pytest -q` 全绿 |
| 代码规模 | src+app 共 16 个文件；单文件均 < 400 行 |
| 依赖 | 项目内 `.venv/` Python 3.12.14（pandas 3.1.2 / numpy 2.5.5 / scipy 1.18.1 / scikit-learn 1.10.0 / plotly / streamlit / pytest） |
| 基线自检 | `compileall src app.py` 通过；`scripts/check_encoding.py` 58 文件 OK；中文源码无 `\ufffd` |
| CI | `.github/workflows/ci.yml`（Python 3.12 / compileall / 编码 / pytest）；run 52104878445（001ac97）与 52105154066（5df8114，tag 所在提交）均 **completed success**；52100028277（dc2f6fb）为失败记录（v0.1.36 修复） |

## 3. 关键指标（合成数据 seed=42，锁定版本，可复现）

| 场站 | 二分类 F1 | Macro-F1 | drift 召回 | 损失电量 | 损失金额 |
|---|---|---|---|---|---|
| 风电 | **0.982** | **0.971** | **0.800** | 505,553.0 kWh | 199,642.99 元 |
| 光伏 | **0.963** | **0.927** | 0.480 | 161,330.9 kWh | 63,709.60 元 |

> **drift 召回上限（重要）**：受物理可观测性限制——风电 31/175、光伏 87/175 条漂移样本
> 分别处于满发区/夜间，传感器读数不影响功率，无法从运行时信号识别。理论上限风电≈0.80、光伏≈0.503。
> 风电已触及上限；光伏已靠近上限。**不要再为把光伏 drift 召回刷到 0.60 而放宽阈值**——会大幅增伪告警。


## 4. 目录 / 关键文件

```
src/config.py        物理参数、单位、默认电价、标签枚举
src/synth_data.py    合成数据 + 5 类故障注入（固定种子）
src/io_utils.py      清洗、物理越限、质量摘要、validate_schema、read_csv_robust（本轮新增）
src/metrics.py       容量因子/等效满发/PR/二分类与多分类指标/混淆
src/wind_model.py    IEC 0.5m/s 分箱、理论曲线、残差、评估
src/pv_model.py      参考发电量、PR、日/月 PR、逆变器效率
src/anomaly.py       规则 + IsolationForest；禁 true_label 作特征；detect_wind 支持传入预计算 ev
src/loss_econ.py     非负损失、按类型归因、日/月汇总、monthly_loss_report（月度报表）、电价折算
src/report.py        汇总 CSV / 异常清单 CSV / HTML 简报
src/pipeline.py      端到端编排（_assemble 复用；wind 复用单次 evaluate_wind）
src/ui_guard.py      看板输入校验（纯函数）
src/ui_tabs.py       五页签渲染（从 app.py 抽出）
src/validate_pv.py   光伏 PR 双口径对标
src/wind_model.py    IEC 分箱 + bin_quality 分箱质量诊断
src/pv_model.py      PR + low_pr_diagnosis 低 PR 日归因
app.py               Streamlit 主流程（侧栏/缓存/编排）
docs/FORMULAS.md     公式 ↔ 源码 ↔ 测试 对照表
```

## 5. 本轮（v0.1.39）做了什么 — 看板 `ui_guard` 拦截「必需列存在但整列无有效数值」

> 本轮为看板输入校验缺陷修复（`src/io_utils.py` 新增纯函数 + `src/ui_guard.py` 接入）；未触碰核心诊断/评估口径文件、未改阈值/常数。

- **症状**：看板入口 `ui_guard.check_analysis_inputs` 仅用 `validate_schema` 查列名；上传 `power_kw` 全 NaN 的风电 CSV 被判「可分析」，
  进入分析后产出全 0 损失 / 空曲线（「成功但全是 0」）。v0.1.38 已修 CLI，看板这条入口仍未拦截。
- **修法**：新增 `io_utils.empty_required_cols(df, kind)`（非 timestamp 必需列 `notna().sum()==0` 即返回该列）；
  `ui_guard.check_analysis_inputs` 列名校验通过后调用它，命中追加**阻断级**问题并返回；CLI `_read_input` 复用同一函数消除双份逻辑。
- **修后**：看板缺有效值的 `power_kw`/`wind_speed`/`poa`/`ac_power_kw` → 阻断（`is_usable=False` 并提示缺哪列）；少量 NaN / partial-year 仍可用；
  完整有效列 `check_analysis_inputs` 返回空列表不变；`is_usable` 的提示级（样本过少/跨度不足）判定未动。
- 新增 `tests/test_ui_guard.py` 5 用例；**358 passed + 1 skipped**；README §9 与 CHANGELOG 同步。未改计算逻辑。

## 5.1 上一轮（v0.1.38）做了什么 — CLI 必需列「存在但整列无有效数值」不再静默输出 0 损失 / 假指标

> 本轮为 CLI 输入校验缺陷修复（`src/cli.py::_read_input`）；未触碰核心诊断/评估口径文件、未改任何阈值/常数。

- **症状（实测）**：必需列在表头存在、但整列 NaN 时 v0.1.37 的列名校验会通过 → `analyze` exit 0：
  风电 `power_kw` 全 NaN → `{"records":50,"loss_kwh":0.0,"unknown_loss_rows":50,...}`（被误读「零损失」）；
  `wind_speed` 全 NaN → 仍报 f1/precision（无有效输入却给分）；`report` 同样生成空报告并 exit 0。
- **根因**：`validate_schema` 只查列名不查有效值；`clean_frame` 把全 NaN / 全脏值 / 全越限列洗成「看起来正常的表」，下游按全 NaN 算出零损失/空曲线。
- **修法**：`_read_input` 在 `clean_frame` 后按 `REQUIRED_COLS`（除 timestamp）统计 `notna().sum()`，任一必需列整列有效值为 0 即抛
  `ValueError("必需列无有效数值：...")`，复用 `main()` 的 try/except → exit 2 + 错误 JSON。仅「整列全空」才失败，少量缺测/partial-year 仍正常。
- **修后**：缺有效值的 `power_kw` / `wind_speed` / `poa` / `ac_power_kw` 均 exit 2、不产结果 JSON / 报告文件；完整有效列行为不变；少量 NaN 仍 exit 0。
- 新增 `tests/test_cli.py` 5 用例；**353 passed + 1 skipped**；README §6.3 与 `src/cli.py` docstring 同步。未改计算逻辑。

## 5.2 上一轮（v0.1.37）做了什么 — CLI `analyze` / `report` 缺必需列不再「成功退出 + 全 0 假结果」

> 本轮为 CLI 输入校验缺陷修复（`src/cli.py::_read_input`）；未触碰核心诊断/评估口径文件、未改任何阈值/常数。

- **症状（实测）**：200 h 风电 CSV 去掉 `power_kw` 后 `python -m src.cli analyze --kind wind --csv ...` 仍 **exit 0**，
  输出 `{"f1":0.0,"precision":0.0,"recall":0.0,"macro_f1":0.1838,"eval_available":true,"loss_kwh":0.0,"degraded":["power_kw"]}`；
  `report` 同样生成一套空报告并 exit 0——用户看到「JSON 成功 + 全是 0」而非「缺必需列，无法分析」。
- **根因**：`_read_input` 只做 `read_csv_robust → clean_frame`，**未调用 `validate_schema`**；看板侧有 `ui_guard` 前置阻断，CLI 没有。
- **修法**：`_read_input` 读取后先 `io_utils.validate_schema(raw, kind)`，缺列抛 `ValueError(f"缺少必需列：{...}")`，
  复用 `main()` 既有 `try/except` → `{"status":"error",...}` + exit 2；复用现有校验函数，不另写必需列判断。
- **修后**：缺 `power_kw` / `poa` / `ac_power_kw` 均 **exit 2**，输出 `{"status":"error","error":"ValueError: 缺少必需列：<列名>"}`，
  不打印 f1/loss、不写 summary/anomaly/html 文件。正常 CSV 行为不变（`records`/`f1`/`loss_kwh`/`degraded` 逐项一致）。
- 新增 `tests/test_cli.py` 5 用例；**348 passed + 1 skipped**；README §6.3 与 `src/cli.py` docstring 同步。未改计算逻辑。

## 5.3 上一轮（v0.1.36）做了什么 — 跨平台确定性：`_interp_curve` 对重复 rpm 的顺序依赖（经用户授权）

> **本次经授权改动了 `src/anomaly.py` 的 `_interp_curve`**。

- **症状**：同一提交 `dc2f6fb`、同一锁定依赖，Windows 本地 338 passed；GitHub Actions（ubuntu-latest）CI run 52100028277
  在 `Tests` 失败 2 项：`test_docs_consistency::test_readme_metrics_match_real_computation`（风电实算 `[0.9915, 0.9726, 0.9819, 0.9704]` vs README `[0.9915, 0.9734, 0.9823, 0.9712]`）
  与 `test_missing_columns::test_with_rpm_labels_unchanged`（drift 召回 0.7943 vs 0.80）。
- **根因**：`_interp_curve` 先 `np.argsort(x_ref)` 再 `np.interp`；参考 x=`rotor_rpm` 有大量重复值（满发 15.0 rpm 533 个点），
  `np.argsort` 默认对相等元素的相对顺序不保证跨平台一致 → 同一 rpm 在不同平台插到不同 ws → `ws_resid` 不同 →
  3 条样本（2023-08-13 20:00 等）漂移标签翻转（Win 151 vs Linux 150 条 sensor_drift）。
- **修法**：同一 x 的多个 y 先取均值（忽略 NaN），再以唯一升序 x 线性插值 → 结果与参考点顺序/平台无关。不改阈值/判据。
- **修后**：Windows 与 Linux（WSL Ubuntu + 锁定依赖）均为 F1 **0.9823** / drift 召回 **0.80** / normal→drift 11 / sensor_drift 151。
  新增 `tests/test_cross_platform_determinism.py` 5 用例；本地 **343 passed + 1 skipped**、Linux 同（Linux 复现环境 docker CLI 挂起，`test_docker_build_optional` 用 `-k not docker_build_optional` 排除；CI 上该测试此前为 skip）。
- 文档：CHANGELOG v0.1.36；FORMULAS §3.1 补插值口径。
- **发布**：2026-12-27 打 annotated tag `v0.1.36` → 推送 → GitHub Release 已发布（非 draft/非 prerelease，assets 0；发布说明 `releases/v0.1.36.md`；CI run 52105154066 for `5df8114` = success）。此前 v0.1.35 的 tag/Release 因 CI failure 暂停未发布，以本版 v0.1.36 作为发布版本。

## 5.4 上一轮（v0.1.35）做了什么 — 光伏缺 inverter_status 时损失基准不再当「全部正常」（经用户授权）

> **本次经授权改动了 `src/loss_econ.py`（核心经济口径文件）**；`pipeline.py` 并入 loss 层降级标记。

- **缺陷（实测）**：`compute_pv_loss` 缺 `inverter_status` 时 `status=zeros` → `normal_day` = 全部白天样本 →
  `PR_design` 0.9128→0.9057、总损失 161,330.9→**152,391.2（−5.5%）**、无降级标记。
- **修法**：缺状态码时用**预测为 normal 的白天样本** PR 中位作降级基准（`pred_label` 来自检测，不读 `true_label`）；
  预测 normal 白天样本 ≤5 退回默认 0.8；无损/无预测标签时退回全部白天（旧行为）。`loss_df.attrs["degraded"]=["inverter_status"]`，
  pipeline 合并进统一 `degraded`/KPI `诊断降级字段`（去重）。
- **修后**：`PR_design` **0.9155**（预测 normal 白天点 3548）、总损失 **164,746.3**（完整列 161,330.9，差 2.1%）。有状态码逐项不变；检测 F1 不变（缺状态码 F1 0.5199）。
- 新增 `tests/test_pv_loss_design_degraded.py` 10 用例；当时 338 passed + 1 skipped；FORMULAS §4 补降级口径；README §9 同步。
- 未改阈值/常数与检测逻辑。

## 5.5 上一轮（v0.1.34）做了什么 — 缺 status 列时的稳健功率曲线拟合（经用户授权）

> **本次经授权改动了 `src/wind_model.py`（核心口径文件）**。

- **缺陷**：`filter_operating` 只在 `status` 存在时按正常状态过滤；缺 `status` 时约 876 条限电/欠性能/停机样本进入分箱中位数 →
  曲线 max |Δ| **20.9 kW**、R² 0.9694→**0.9263**，且 `evaluate_wind` 无降级标记。
- **修法**：新增 `fit_robust_curve(df)`：全部功率>0 样本先拟合，再按残差 `resid < −0.15·P_rated`（复用 `DRIFT_UNDERPERF_RATIO`）迭代筛点（最多 3 轮，筛空回退保留上一轮）。
  缺 status 时 `evaluate_wind` 用内点重拟分箱表与曲线，返回 `degraded=["status"]`，`summary` 新增 `曲线拟合样本数`；有 status 时原路径逐行不变。
- **修后（缺 status 全年）**：R² **0.9946**、内点 7066/7385、max |Δ| **4.47 kW**、mean 0.73；损失 491,822.5→**504,686**（完整列 505,553）；F1 仍 0.6133（缺状态码的边界）。
- **有 status**：R² 0.9694 / F1 0.9823 / 损失 505,553.0 / 曲线拟合样本数 6616，逐项不变；`degraded=[]`。不依赖 `true_label`。
- 新增 `tests/test_missing_status_curve.py` 12 用例；**328 passed + 1 skipped**；FORMULAS §1.10；README §9 同步。
- 未改阈值/常数（复用 0.15 比值）；稳健拟合对非默认/乱序索引、全 0 功率、减半功率等边界有测试。

## 5.6 上一轮（v0.1.33）做了什么 — PR 温度灵敏度不可得时不再返回全 0（经用户授权）

> **本次经授权改动了 `src/pv_model.py`（核心口径文件）**；`ui_tabs.py` 看板同步。

- **缺陷**：`pr_temp_sensitivity` 在缺 `module_temp`/`poa`、空输入、全夜间或全 NaN 时返回 `gamma_*=0.0, spread_pp=0.0, n_samples=0`；
  看板 `if sens:`（非空 dict 恒真）把「灵敏度 0.00 百分点 / 期望PR 0.0000」当正常结果展示。
- **修法**：不可得 → `gamma_*`/`spread_pp` 为 `None`、`n_samples=0`、`delta_pp_vs_base={}`、`available=False`；
  可用时数值不变 + `available=True`。看板 Tab3 仅在 `available` 时显示 KPI，否则 `st.info` 提示「不可得」。
- **可用值不变**（seed=42 全年）：0.9027 / 0.8899 / 0.8772，spread 2.543pp，n_samples 3890。
- 测试：`tests/test_pr_sensitivity.py` 重建 12 用例（原 `test_sensitivity_empty` 的 `spread_pp == 0.0` 按修复后正确行为改为 `None`）；
  **316 passed + 1 skipped**；FORMULAS §2.6、README §9/§10 同步。
- 未改主 PR 口径、异常检测和任何阈值。

## 5.7 上一轮（v0.1.32）做了什么 — 缺失值长缺口不再被插值伪造、未知损失不再当 0（经用户授权）

> **本次经授权改动了 `src/io_utils.py` / `src/loss_econ.py`（核心口径文件）**。

- **缺陷（实测，seed=42）**：2000 h 风电样本 `power_kw` 缺 10 h（index 10..19）→ `fill_missing` 线性插值成 1263→1037 kW 直线斜坡，
  插入功率曲线拟合与残差后异常 296→**1311**、总损失 **158,017→1,358,862 kWh（8.6 倍）**；不插值则 actual=0 → loss=theo（100% 虚高）；全 NaN AC 换算成 47,882 kWh。
- **修法**：`fill_missing(..., max_gap=2)` 只填连续内部缺口 ≤2，更长/首尾缺口保留 NaN（`max_gap=None` 恢复旧行为）；
  `loss_econ._finalize`：theo/actual 缺失 → `loss_kwh`/`loss_yuan` = NaN；`loss_summary` 跳过 NaN、新增 `未知损失行数`、损失率分母只取已知行理论电量。
- **修后**：2000 h+10 h 缺口 → 损失 157,633.3（基线 158,017.8）、异常 296、F1 0.9732、未知行 10；PV 500 h+10 h AC 缺口 → 4,123.8（基线 4,202.2）；
  全 NaN AC → 总损失 0、未知 50。≤2 h 短缺口仍插值；全年完整数据未知行 0、指标/损失与基线一致（风电 F1 0.9823 / 505,553.0；光伏 0.9630 / 161,330.9）。
- 可见性：pipeline `unknown_loss_rows`、loss_summary `未知损失行数`、CLI JSON 同名字段、看板 Tab5 warning。
- 新增 `tests/test_missing_gap.py` 13 用例；**309 passed + 1 skipped**；FORMULAS §6.2；README §9。
- 未改 `ffill`/`zero` 填充方式、异常判定阈值与检测逻辑。

## 5.8 上一轮（v0.1.31）做了什么 — 无 true_label 时评估指标显示「不可得」而非 0.0

- **缺陷**：真实上传数据无 `true_label` → `evaluate_detection` 返回空 metrics → pipeline 用 `.get("f1", 0.0)` 写成 KPI 0.0；
  HTML 输出「二分类 F1：0.0000」；看板 Tab4 KPI 显示 0.000；CLI `analyze` 输出 `f1: 0.0`——看起来像「模型很差」，实为「没算」。
- **修法**：汇总/展示层区分「不可得」与「零分」：pipeline 增 `eval_available`，无真值时 `二分类F1`/`多分类MacroF1` 为 `None` + KPI `离线评估`；
  CLI JSON 四指标 `null` + `eval_available: false`；看板 Tab4 KPI 显示「不可得」+ `st.info`；HTML 评估小节显示「不可得」+ 缺 true_label 说明，
  KPI 的 `None` 渲染为「不可得」。有 true_label 时数值不变；无真值时预测/损失照常；底层 `metrics` 空输入 0.0 契约未动。
- 新增 `tests/test_no_label_metrics.py` 10 用例；**296 passed + 1 skipped**；FORMULAS §3.6；README §9 同步。
- 未改核心口径文件（pipeline/cli/report/ui_tabs 属编排与展示层）。

## 5.9 上一轮（v0.1.30）做了什么 — 光伏缺 dc 时逆变器效率不再静默报 0.0（经用户授权）

> **本次经授权改动了 `src/pv_model.py`（核心口径文件）**；`pipeline.py` / `ui_tabs.py` 同步降级可见。

- **缺陷**：`evaluate_pv` 缺 `dc_power_kw` 时 `inv_eff` 列不存在 → `summary["逆变器效率均值"]=0.0`，
  看板 KPI 显示「逆变器效率 0.0」，像效率 0%，实为不可得。完整列实测 0.9168。
- **修法**：`has_dc` 区分——缺 dc 列 → `逆变器效率均值=None` + 返回字典 `degraded=["dc_power_kw"]`；
  「列存在但全夜间无有效值 / 全 NaN」仍为 0.0（既有 `test_evaluate_pv_all_night_no_nan_inv_eff` 锁定，不误报缺列）。
  看板光伏 KPI 对 None 显示「不可得（缺 dc_power_kw）」；pipeline 把 `evaluate_pv["degraded"]` 合并进 `degraded` 与 KPI `诊断降级字段`（去重）。
- **锁定**：`low_pr_diagnosis` 缺 dc 时 `inv_eff_median`=None、cause 不变（14 天）；缺 dc 时其余 summary 键与完整列一致。
- 新增 `tests/test_pv_degraded_efficiency.py` 8 用例；**286 passed + 1 skipped**；FORMULAS §2.3 补缺列口径。
- 正常路径 η_inv 计算、PR/损失与阈值不变；光伏 F1 0.9630 / 风电 F1 0.9823。

## 5.10 上一轮（v0.1.29）做了什么 — 容量因子差距的小时数口径修复（经用户授权）

> **本次经授权改动了 `src/wind_model.py`（核心口径文件）**。用户已授权修复缺陷类改动。

- **缺陷**：`capacity_factor_gap(hours=8760.0)` 默认写死全年小时数，但 `cf_actual` 分母是实测功率点数。
  上传数据通常不足一年 → 300 h 数据实际 CF 0.0116（正确 0.3392，差 29 倍）、gap 0.3626（正确 0.0350）、
  gap_ratio 0.969（正确 0.0935）；与同页 `summary["容量因子"]=0.3392` 自相矛盾。1000/2000/4000 h 同样被低估。
- **修法**：`hours: float | None = None`；默认 → 实际 CF 分母取实际有效功率点数（= 数据覆盖小时数）；
  理论 CF 仍按 8760 h 年化（归一化后对 hours 不敏感）。显式 `hours=` 保持向后兼容。
- **修后**：300 h → 0.3392 / 0.0350 / 0.0935；1000 h → 0.3425 / 0.0411 / 0.1072；2000 h → 0.3283 / 0.0438 / 0.1177；
  **全年 8760 行与修复前逐位一致**（0.2901 / 0.2556 / 0.0345，ratio 0.1190）。
  恒等式 `gap == cf_theoretical − cf_actual` 与 `summary["容量因子差距"] == 理论 − 容量因子` 各窗口成立。
- 新增 `tests/test_cf_gap_partial.py` 10 用例；**278 passed + 1 skipped**；FORMULAS §1.7 补口径。
- `evaluate_wind.summary["容量因子"]` 口径未动；风电 F1/损失不变。

## 5.11 上一轮（v0.1.28）做了什么 — 光伏缺可选诊断列不再静默误报（经用户授权）

> **本次经授权改动了 `src/anomaly.py`（核心诊断口径文件）**。

- **缺陷（全年 seed=42 实测）**：缺 `dc_power_kw` → `dc=0` → `dc_yield=0` → 温度归一化产额判据全量误报
  （normal→drift **3312**、P 0.2703 / F1 0.4193）；缺 `module_temp` → 退回未归一化产额（normal→drift **120**、F1 0.9194）。
- **修法**：`has_dc`/`has_temp`/`has_status`/`has_ghi` 把关；缺 dc 跳过产额漂移与逆变器效率判据，欠性能基准改用正常白天 PR 中位；
  缺 module_temp 时产额判据置 NaN（只留 GHI 判据）；缺 inverter_status 不再把缺失当正常（状态码判据跳过）；
  IF 只用可用维度；降级模式（缺 dc 或 module_temp）未知异常兜底阈值 0.85→0.95（消 15 条正常高辐照误判）。
- **修后**：缺 dc → normal 误报 **0**、P **1.000**、F1 **0.9429**、drift 0.1086（19 条 GHI 判据全为真漂移）、underperform 1.0；
  缺 module_temp → normal 误报 **0**、F1 **0.9536**；缺 ghi → F1 0.9630 不变；缺 inverter_status → 限电/降容召回 0、F1 0.5199（真实边界）。
  **完整列逐行不变**：P 0.9967 / F1 0.9630 / drift 0.480 / normal→drift 0；`attrs["degraded"]=[]`。
- 新增 `tests/test_missing_columns_pv.py` 14 用例；**268 passed + 1 skipped**；FORMULAS §3.5；README §9 同步。
- 未改 config 阈值/常数。可见降级链沿用 v0.1.27（attrs → pipeline degraded/KPI → CLI JSON → 看板 warning → HTML 提示）。

## 5.12 上一轮（v0.1.27）做了什么 — 缺可选诊断列不再静默过度诊断（经用户授权）

> **本次经授权改动了 `src/anomaly.py`（核心诊断口径文件）**，另改 pipeline/cli/report/ui_tabs 以让降级可见。

- **缺陷**：`anomaly._col` 缺列返回全 0 → 缺 `rotor_rpm` 被当成「转速=0」，掩蔽式漂移/停机转速分支对正常近切入样本全量触发
  （2000 h 子集 normal→drift 6→83）；缺 `status` 被当成「状态正常」（F1 0.9823→0.6133）。
- **修法**：`has_rpm` / `has_status` 把关——掩蔽漂移、`ws_resid` 判据、停机转速分支在缺列时显式跳过；保留功率残差类判据；
  IF 缺 rpm 时只用 `[resid, ws, power, ws_resid]`。完整列时特征顺序/结果逐行不变（F1 0.9823、drift 0.800、normal→drift 11）。
- **修后全年（缺 rotor_rpm）**：precision 1.000、F1 0.9714、drift 0.5829、normal→drift 0、停机数 263 不变；
  缺 status：normal→drift 0，但限电/欠性能召回 0（依赖状态码，降级真实能力边界，F1 0.6133）。
- **降级可见**：`anomaly._mark_degraded` → `df.attrs["degraded"]`；pipeline `degraded` 键 + KPI `诊断降级字段`；
  CLI JSON `degraded`；看板 Tab1/Tab4 warning；HTML 简报顶部提示（`ReportInputs.degraded`）。
- 新增 `tests/test_missing_columns.py` 13 用例；**254 passed + 1 skipped**；FORMULAS §3.4；README §9 重写（并补记光伏缺列仍存问题）。
- 未改阈值/常数；完整列指标与损失不变。光伏缺列同类问题已在本轮 v0.1.28 修复。

## 5.13 上一轮（v0.1.26）做了什么 — 工程化门禁

- `Dockerfile`：`RUN python -m src.synth_data || true` → 去掉 `|| true`，合成数据生成失败即构建失败；
  `FROM python:3.11-slim` → `python:3.12-slim`（锁定的 numpy 2.5.5 / scipy 1.18.1 / scikit-learn 1.10.0 声明
  `Requires-Python >=3.12`，旧镜像 `pip install` 即失败——真实缺陷）。`scripts/setup.bat` 版本门槛 3.11→3.12。
- 新增 `.github/workflows/ci.yml`：push main / PR，Python 3.12 + `requirements.txt`，compileall → `scripts/check_encoding.py` → `pytest -q`。
- 新增 `scripts/check_encoding.py`（std-lib，ASCII 输出）：全仓文本 UTF-8 / 无 `\ufffd` / 无私用区，失败 exit 1。
- 新增 `tests/test_engineering_gates.py` 13 用例 + 更新 `test_packaging.py` 版本断言；README 增 §10.2、同步 Docker 小节与用例数。
- **241 passed + 1 skipped**；合成数据生成与仓库内 `data/sample_*.csv` SHA-256 一致（可复现）。
- 未执行：`docker build`（本机无 Docker）、`git push` 与远端 CI；均如实标注，不宣称已验。

## 5.14 上一轮（v0.1.25）做了什么 — 文档与口径一致性

- README §7 指标表对齐真实计算：光伏旧行（P 0.959 / R 0.925 / F1 0.942 / Macro 0.899 / drift 0.44）已过期，
  改为 P 0.9967 / R 0.9315 / F1 0.9630 / Macro 0.9273 / drift 0.48 / normal 0.9995；风电补 4 位小数。
- README 过期表述清理：「70 用例」→ 228 passed + 1 skipped；「六页签看板」「165+ 用例」→ 五页签 / 228 passed。
- PR 对标偏差表新增「逐小时·仅正常状态」行（3400 h，0.0252 / 0.0619 / 0.2433），并标明 3890 h 是含故障样本的
  `compare_pr` 原表；`reports/pv_pr_deviation.csv` 为日聚合明细。
- `docs/FORMULAS.md` 风电章节去重：两个 §1.6 → §1.8 功率曲线拟合优度 R²、§1.9 残差；`wind_model.py::bin_quality`
  docstring 引用 §1.5 → §1.4.1。
- 新增 `tests/test_docs_consistency.py` 9 用例（全年实算 vs README 表、页签数、FORMULAS 编号与引用、版本同步）；
  **228 passed + 1 skipped**；AGENTS.md 用例数同步。未改计算逻辑。
- 交接/口径核对结论：README §9 缺可选列降级说明仍成立（见下一轮候选）。

## 5.15 上一轮（v0.1.24）做了什么 — 数据清洗鲁棒性

- `io_utils.clean_frame`：测量列统一转数值，脏文本置 `NaN` 并计数 `n_invalid_numeric`（修复 `TypeError: str < float` 崩溃）；
  新增 `n_invalid_time` 显式记录无效时间被剔除行数；时间解析改 `format="mixed"` 支持同列混用日期格式。
- `io_utils.read_csv_robust`：文件路径入口改为「读字节 → 解码 → 嗅探分隔符」，修复分号/制表符文件读成单列。
- `report.quality_csv_frame` / `QualitySummary.as_dict` 增两行计数（旧键不变）；FORMULAS §6 / §6.1；CHANGELOG v0.1.24。
- 新增 `tests/test_clean_robustness.py` 11 用例；**219 passed + 1 skipped**；检测指标与损失不变。

## 5.16 上一轮（v0.1.23）摘要

- 新增 `pv_model.pr_temp_sensitivity`（三档温度系数期望 PR，spread≈2.54pp）；pipeline 增 pr_sensitivity，Tab3 显示。
- 只做离线灵敏度不改主口径；新增 5 测试，**208 passed + 1 skipped**；FORMULAS §2.6。

## 5.17 上一轮（v0.1.22）摘要

- 新增 `anomaly.attribution_frame`；pipeline 增 `attribution`（true_label 仅离线对照）。
- 看板 Tab4 + HTML 增按类 TP/FP/FN 诊断表，无真值安全跳过。新增 5 测试，**203 passed + 1 skipped**；FORMULAS §3.3。

## 5.18 上一轮（v0.1.21）摘要

- 新增 `wind_model.capacity_factor_gap`（Weibull 理论 CF vs 实际 CF）；summary 增理论容量因子/差距，Tab2 显示。
- （原计划的限电平坦截断检测因数据不支撑、会伤 precision，按纪律改做本目标。）新增 6 测试，**198 passed + 1 skipped**；FORMULAS §1.7。

## 5.19 上一轮（v0.1.20）摘要

- 新增 `report.ReportInputs` dataclass 收敛报告参数；export_html_report/export_all 支持 inputs=，旧签名完全兼容。
- cli/ui_tabs 调用点改用 dataclass；新增 5 测试，**192 passed + 1 skipped**。

## 5.20 上一轮（v0.1.19）摘要

- 新增 `loss_econ.recoverable_loss`：限电(外部) vs 欠性能/漂移(可修复) 拆分，含 recoverable_kwh/yuan。
- pipeline 暴露 recoverable；看板 Tab5 增可恢复损失 KPI；HTML 损失小节增摘要。
- 新增 6 测试，**187 passed + 1 skipped**；FORMULAS §4.2。

## 5.21 上一轮（v0.1.18）摘要

- 新增 `src/cli.py`（argparse）：`synth`/`analyze`/`report` 子命令，复用 pipeline/report 不复制口径。
- 新增 5 测试，**181 passed + 1 skipped**；README 增 CLI 用法。

## 5.22 上一轮（v0.1.17）摘要

- 新增 `metrics.anomaly_by_month`（pred_label×月计数，求和=记录数）；Tab4 增汇总表+异常清单下载。
- 新增 5 测试，**176 passed + 1 skipped**；FORMULAS §3.2。

## 5.23 上一轮（v0.1.16）摘要

- 新增 `tests/test_packaging.py`（Dockerfile/dockerignore/requirements/脚本静态校验）。
- 修复真实问题：`scripts/*.bat` 含中文违反纯 ASCII 规则，已全部改纯 ASCII；setup.bat 增 Python≥3.11 检查。
- README 增 Docker 运行小节；**171 passed + 1 skipped**。

## 5.24 上一轮（v0.1.15）摘要

- 新增数据质量报告：`quality_csv_frame`/`export_quality`/`quality_html`，HTML 增「数据质量」小节。
- `data_quality` 参数与风机质量 `quality` 区分；看板 Tab1/Tab6 增质量报告下载；新增 6 测试，**165 全绿**；FORMULAS §5.2。

## 5.25 上一轮（v0.1.14）摘要

- `report.export_all` 支持 `low_pr`/`quality`：光伏导出 `low_pr_<kind>.csv`。
- HTML 增「风机质量与风资源」「低 PR 日诊断」小节，无数据给占位不崩；新增 5 测试，**159 全绿**；FORMULAS §5.1。

## 5.26 上一轮（v0.1.13）摘要

- 新增 `wind_model.fit_weibull` / `wind_power_density` / `weibull_theoretical_energy`（Weibull 风资源评估）。
- `evaluate_wind.summary` 增 Weibull_k/c；Tab2 显示；config 增 AIR_DENSITY_DEFAULT。
- quad 积分 vs 网格积分偏差≈0.0%（自洽）；新增 8 测试，**154 全绿**；FORMULAS §1.6。

## 5.27 上一轮（v0.1.12）摘要

- 光伏漂移判据改温度归一化产额比（`ratio<0.90`），normal→drift 误报 52→0；
  光伏 P 0.9967 / F1 0.963 / MacroF1 0.927 / driftR 0.480（均提升），underR 仍 1.0。
- 新增 `anomaly.attribution_summary`（离线 TP/FP/FN）；新增 8 测试，**146 全绿**。
- 更新 FORMULAS §3.0 / CHANGELOG / 版本 0.1.12。

## 5.28 上三轮（v0.1.9 / 0.1.10 / 0.1.11）摘要

- v0.1.9：风电 `bin_quality`（覆盖率分子取有效区间[3,25]）+ Tab2 三个 KPI；127 测试。
- v0.1.10：光伏 `low_pr_diagnosis`（逆变器效率低/低辐照/疑似欠性能归因）+ Tab3 表；134 测试。
- v0.1.11：`detect_wind`/`compute_wind_loss` 支持复用 `ev`，`evaluate_wind` 调用 3→1；138 测试。

## 5.29 上一轮（v0.1.8）摘要

- 新增 `src/ui_guard.py`（纯函数）：空表/缺列/无有效时间为阻断，样本过少/跨度不足为提示。
- `app.py` 前置校验 + `run_analysis` try/except，阻断即提示不分析、异常展开 `st.exception`，不白屏。
- 空 CSV/无关文件上传场景实测：有明确中文提示、不崩溃；Streamlit 健康 200。
- `config.py` 增 `MIN_ROWS_WARN`/`MIN_DAYS_WARN`；新增 7 测试，**121 全绿**。

## 5.30 上一轮（v0.1.7）摘要

- 新增 `src/validate_pv.py`：光伏 PR 双口径对标（ours=IEC 61724 能量口径；ref=解析期望，不读 AC）。
- 日聚合偏差 mean_abs_diff=**0.0105**（<0.02 门限）；逐小时 0.0722（噪声放大，仅明细）。
- 产出 `reports/pv_pr_deviation.csv`；README「8.1 对标验证」偏差表；FORMULAS §7。
- 新增 8 个测试（含 ref 独立性验证），**114 全绿**。

## 5.31 上一轮（v0.1.6）摘要

- 新增 `loss_econ.monthly_loss_report`（月度损失电量/金额/损失率/主因），pipeline 增 `monthly_report` 键。
- 看板 Tab5 增月度损失报表 + CSV 下载；HTML 简报增「月度损失报表」小节。
- 补齐 `LICENSE`（MIT），README 增「交付物与契约」「许可」两节（公开仓库必需）。
- 新增 6 个测试（月度报表列/求和一致/主因合法/零损月/空输入/HTML 含月度节），**106 全绿**。
- 更新 FORMULAS 4.1 / CHANGELOG / 版本 0.1.6。

## 5.32 更早（v0.1.5）摘要
- 风电新增「掩蔽式漂移」判据（状态正常 + 功率≈0 + 风速≥切入 + 转速≈0），drift 召回 0.697→0.800，F1 不变、Macro-F1↑。
- 光伏欠性能 PR 边距 0.15→0.20，二分类 F1 0.920→0.942、Macro-F1 0.884→0.899。
- 异常诊断阈值全部移入 `config.py` 常量，便于调参与追溯。
- 新增 6 个 pytest 用例（含全年真实指标下限守卫），**100 全绿**。
- 更新 `docs/FORMULAS.md`（3.1 drift 判据 + 可观测上限）、CHANGELOG、版本 0.1.5。

## 6. 验证方式

```powershell
cd D:\devspace\scada-platform
.venv\Scripts\python.exe -m pytest -q                     # 应 343 passed + 1 skipped
.venv\Scripts\python.exe -m compileall src app.py         # 应 exit 0
.venv\Scripts\python.exe scripts\check_encoding.py       # 应 [encoding] OK
.venv\Scripts\python.exe -m streamlit run app.py          # 看板
```

## 7. 已知局限（不要夸大）

- 合成数据非真实 SCADA，统计特性简化，不可外推真实场站。
- 未做真实尾流 / 精细 POA / 遮挡模型；未用深度学习。
- 电价简化为固定上网电价，未计分时、补贴、考核罚款。
- 数据接入只校验「列名 + 时间列」并做编码/分隔符兜底；**不做单位量纲换算、时区归一、跨文件对齐**。
- 缺可选列（风电 rotor_rpm、光伏 ghi/dc_power_kw）时对应判据降级跳过，检测能力下降但流程不中断。
- 传感器漂移召回受**物理可观测性上限**约束（风电≈0.80、光伏≈0.503），不是算法缺陷；详见 docs/FORMULAS.md 3.1。
