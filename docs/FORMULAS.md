# 公式与源码/测试对照表

> 全部公式均标注所依赖的物理与业务假设。合成数据仅为方法演示。

## 1. 风电

### 1.1 简化功率曲线（合成与理论基准）
原文件：`src/synth_data.py::wind_power_curve` / 测试：`tests/test_wind.py::test_wind_power_curve_regions`

```
P(v) = 0                       , v < v_in 或 v ≥ v_out
     = P_rated · ((v−v_in)/(v_r−v_in))³ , v_in ≤ v < v_r
     = P_rated                 , v_r ≤ v < v_out
```
假设：`v_in=3 m/s`，`v_r=12 m/s`，`v_out=25 m/s`，`P_rated=2000 kW`；切入-额定段用三次曲线（端点连续）。

### 1.2 容量因子 CF
原文件：`src/metrics.py::capacity_factor` / 测试：`tests/test_wind.py::test_capacity_factor_bounds`

```
CF = Σ P_i / (P_rated · N_h)
```
假设：逐小时功率，`N_h` 为有效小时数；量纲 kW/(kW)=无量纲。

### 1.3 等效满发小时
原文件：`src/metrics.py::equivalent_full_load_hours` / 测试：`tests/test_wind.py::test_equivalent_hours`

```
E_full = Σ P_i / P_rated   (小时)
```

### 1.4 IEC 分箱与理论曲线
原文件：`src/wind_model.py::bin_power_curve`、`fit_theoretical_curve` / 测试：`tests/test_wind.py::test_bin_power_curve_columns`

- 分箱：[0,25]，步长 0.5 m/s，左闭右开。
- 仅用 `status==0`（正常）且功率>0 的样本拟合。
- 每箱统计：均值 `μ_b`、中位数 `m_b`、计数 `n_b`、标准差 `σ_b`。
- 理论曲线：`P_theo(v_b)=smooth(max_accumulate(m_b))`，并裁剪到 `[0, P_rated]`。
- 任意风速插值：`P_theo(v)=interp(v, v_b, P_theo(v_b))`。

### 1.4.1 分箱质量指标（v0.1.9）
原文件：`src/wind_model.py::bin_quality` / 测试：`tests/test_wind.py::test_bin_quality_*`

```
分母取功率曲线有效区间 [v_in, v_out]（默认 3~25 m/s，共 44 个 0.5 箱）：
  n_expected      = round((v_out − v_in)/step)
  n_bins          = 有样本(count>0)的箱数
  coverage        = 有效区间内有样本箱数 / n_expected        ∈[0,1]
  empty_bins      = max(n_expected − 有样本箱数, 0)           （有效区间内的空洞）
  low_count_bins  = count 满足 0<count<min_count(默认10) 的箱数
```
- **为何分母取有效区间**：切入以下（<3 m/s）风电机组不发电，天然无功率样本；
  若把 0~3 计入分母，物理必然空白会被误判为数据缺陷。故只看 [v_in, v_out]。
- 口径含义：`coverage` 反映功率曲线由样本支撑的覆盖程度；`low_count_bins` 提示高风速尾部样本稀疏（均值不可靠）。
- 实测（全年合成数据）：coverage=1.0（44/44 箱均有样本）、empty_bins=0、low_count_bins=10（约 >18 m/s 尾部）。
- 该指标**只诊断质量，不改理论曲线算法**（不影响 F1/损失）。

### 1.6 Weibull 风速分布拟合与风资源评估（v0.1.13）
原文件：`src/wind_model.py::fit_weibull` / `wind_power_density` / `weibull_theoretical_energy`
测试：`tests/test_weibull.py`

```
Weibull 两参数: f(v) = (k/c)·(v/c)^(k−1)·exp(−(v/c)^k)
  k(形状), c(尺度)：scipy weibull_min.fit 的 MLE（loc 固定 0），失败时用矩估计回退
  样本口径：原始风速序列，仅剔 NaN/负值，**不做功率或状态筛选**（避免截断偏置）

风功率密度(W/m²) = ½·ρ·E[v³]，ρ = AIR_DENSITY_DEFAULT = 1.225 kg/m³

年理论发电量(kWh) = 8760 · ∫_{v_in}^{v_out} P(v)·f(v) dv   （quad 数值积分）
```
- `evaluate_wind.summary` 增 `Weibull_k` / `Weibull_c`（向后兼容）。
- 一致性验证：`quad` 积分与密集网格 `trapezoid` 积分偏差 < 0.01%（实测 0.0%），证明积分实现正确。
- 实测全年合成数据：k≈1.90、c≈8.53 m/s、风功率密度≈542 W/m²、年理论电量≈5.08 GWh。
- 口径差异说明：分箱积分是**离散**（按 0.5 m/s 箱），Weibull 积分是**连续**，两者口径不同，故本包以「quad vs 网格」自洽校验，不宣称与分箱法等同。

### 1.7 Weibull 理论容量因子 vs 实际容量因子（v0.1.21；小时数口径 v0.1.29）
原文件：`src/wind_model.py::capacity_factor_gap` / 测试：`tests/test_cf_gap.py`、`tests/test_cf_gap_partial.py`

```
cf_theoretical = weibull_theoretical_energy / (P_rated · hours)
cf_actual      = capacity_factor(actual_power, n_hours=hours)
gap            = cf_theoretical − cf_actual
gap_ratio      = gap / cf_theoretical
```
- 物理含义：`cf_theoretical` 是"若机组按理论功率曲线满性能运行、无停机/限电/欠性能"的容量因子；
  实际 CF 必然 ≤ 理论 CF（差距即各类损失的能量占比）。若 `gap < 0`（实际高于理论）说明曲线或数据异常。
- 实测全年合成数据：理论 CF≈0.290、实际 CF≈0.256、gap≈0.0345（gap_ratio≈11.9%），与损失率同量级，合理。
- `evaluate_wind.summary` 增 `理论容量因子` / `容量因子差距`（向后兼容）。

**小时数口径（v0.1.29 修复）**：`hours` 默认 `None` → 实际 CF 的分母取**数据实际有效功率点数**（逐小时数据即数据覆盖小时数）；
理论 CF 仍按 8760 h 年化（`e_theo` 与 `hours` 成正比、归一化抵消，对 hours 不敏感）。
- 修复前 `hours` 默认写死 8760：上传数据通常不足一年，`cf_actual = ΣP/(P_rated·8760)` 被压低 1~29 倍，
  300 h 数据实际 CF **0.0116**（正确 0.3392）、gap **0.3626**（正确 0.0350）、gap_ratio 0.969（正确 0.0935），
  与同页 `summary["容量因子"]=0.3392` 自相矛盾。
- 修后恒等式 `summary["容量因子差距"] == summary["理论容量因子"] − summary["容量因子"]` 对 300/2000/8760 h 均成立（§1.7 测试）。
- 显式传 `hours=` 仍按调用者给的时长（向后兼容）；全年 8760 行三指标与修复前完全一致（0.2901 / 0.2556 / 0.0345）。

### 1.10 缺 status 列时的稳健曲线拟合（v0.1.34，经用户授权改 `wind_model.py`）

原文件：`src/wind_model.py::fit_robust_curve` / `evaluate_wind` / 测试：`tests/test_missing_status_curve.py`

- **缺陷（实测，seed=42 全年）**：有 `status` 时 `filter_operating` 只用 `status==0` 的正常样本拟合曲线；
  缺 `status` 时该过滤被跳过（`if status_col in out.columns`），限电/欠性能/停机样本（约 876 条）全部进入分箱中位数 →
  曲线在若干风速箱被压偏（max |Δ| 20.9 kW）、R² 0.9694→0.9263，且无任何降级标记。
- **修法（仅缺 status 分支）**：`fit_robust_curve` 先用全部功率>0 样本拟合，再按残差 `resid < −k·P_rated`
  （k=`DRIFT_UNDERPERF_RATIO`=0.15，与欠性能判据同源，不改阈值）迭代筛掉显著偏低点，最多 3 轮至内点集合不再变化；
  筛空则保留上一轮结果。随后曲线/分箱表只用内点重拟。返回 `degraded=["status"]`（`evaluate_wind`）。
- **修后（缺 status 全年）**：R²（在内点上）0.9946、内点 7066 / 7385；理论曲线与完整列曲线的 max |Δ| 20.90→4.47 kW、mean |Δ| 2.18→0.73 kW；
  风电 F1 仍 0.6133（缺 status → curtailment/underperform 判据不可用，是既有降级边界）、drift 召回 0.6857；损失 504,686 kWh（原 491,822.5）。
- **有 status 时逐行不变**：仍为 `filter_operating` 原路径，曲线/max CF 0.2901、F1 0.9823、loss 505,553.0、R² 0.9694 与之前一致；
  `degraded=[]`。`summary` 新增 `曲线拟合样本数`（有 status 时 = 运行正常样本数 6616）。
- **可见降级**：`evaluate_wind` 结果键 `degraded=["status"]`；pipeline 已有汇总逻辑把它并入 `degraded`/KPI `诊断降级字段`；
  `anomaly.detect_wind` 自身的 `attrs["degraded"]` 仍按缺失列标记（两处都有 status）。

### 1.8 功率曲线拟合优度 R²
原文件：`src/metrics.py::r2_score_np` / 测试：`tests/test_wind.py::test_r2_perfect`

```
R² = 1 − Σ(P_actual−P_theo)² / Σ(P_actual−mean(P_actual))²
```

### 1.9 残差
原文件：`src/wind_model.py::evaluate_wind`、`deviation_summary`

```
r_i = P_actual,i − P_theo(v_i)
```
欠性能判据参考：`r_i < −0.15·P_rated`。

---

## 2. 光伏

### 2.1 参考发电量
原文件：`src/pv_model.py::reference_energy_kwh` / 测试：`tests/test_pv.py::test_reference_energy_formula`

```
E_ref,i = (POA_i / 1000) · P_cap       (kWh)
```
假设：逐小时 `POA_i`(W/m²) 数值即该小时辐照量 Wh/m²，除以 1000 得 kWh/m²；`P_cap=1000 kWp`。

### 2.2 性能比 PR（IEC 61724）
原文件：`src/pv_model.py::performance_ratio`、`daily_pr`、`monthly_pr` / 测试：`tests/test_pv.py::test_performance_ratio_basic`

```
PR_i = E_ac,i / E_ref,i                  （E_ref,i>0，否则 NaN）
日 PR = ΣE_ac / ΣE_ref ；月 PR 同理
```
假设：PR_ref=1，直接反映系统综合效率（含温度、逆变器、线损、污损等）。

### 2.3 逆变器效率（缺列口径 v0.1.30）
原文件：`src/pv_model.py::inverter_efficiency` / `evaluate_pv` / 测试：`tests/test_pv.py::test_inverter_efficiency`、`tests/test_pv_degraded_efficiency.py`

```
η_inv = AC / DC     （DC>0，否则 NaN）
```

- `evaluate_pv.summary["逆变器效率均值"]` = 白天（ref_kwh>0）有效 η_inv 的均值（4 位小数）；完整列全年合成数据 = 0.9168。
- **缺 `dc_power_kw` 列**：DC 不可得 → 逆变器效率不可得 → 返回 `None`，**不是 0.0**（0.0 会被误读为「效率 0%」）；
  返回字典 `degraded = ["dc_power_kw"]`。看板 KPI 对 None 显示「不可得（缺 dc_power_kw）」。
- **列存在但全夜间无有效值 / 全 NaN**：沿用 0.0（既有回归测试锁定，不误报为缺列）；`degraded` 为空。
- `pipeline` 把 `evaluate_pv["degraded"]` 并入结果键 `degraded` 与 KPI `诊断降级字段`（与 anomaly 的 attrs 标记去重合并）。
- 仅改「不可得时的返回值与可见性」，正常路径的 η_inv 计算与阈值不变。

### 2.4 组件温度修正（合成模型）
原文件：`src/synth_data.py::generate_pv_dataframe`

```
T_mod ≈ 20 + 0.028·POA + 季节项
DC_theory = P_cap · (POA/1000) · (1 + γ·(T_mod − 25))
γ = −0.004 /℃
```

### 2.5 低 PR 日诊断与归因（v0.1.10）
原文件：`src/pv_model.py::low_pr_diagnosis` / 测试：`tests/test_low_pr.py`

对每个日 PR < 0.7 的日子，按优先级归因：
```
若 inv_eff_median < 0.85        → "逆变器效率低"（逆变侧/设备问题）
否则若 白天平均 POA < 300 W/m²   → "低辐照天气"（外部资源，非缺陷）
否则                             → "疑似欠性能"（辐照正常但 PR 偏低，需排查）
```
- `inv_eff_median`：当日白天 AC/DC 效率中位数；`白天平均 POA`：当日有辐照时段 POA 均值。
- 只诊断、不改 PR 计算与 anomaly 判定；实测全年合成数据 14 个低 PR 日（11 疑似欠性能 + 3 低辐照）。
- 参数（threshold=0.7 / low_poa=300 / low_inv_eff=0.85）为可配置默认，非硬编码结论。

### 2.6 PR 温度系数灵敏度（v0.1.23；不可得口径 v0.1.33）
原文件：`src/pv_model.py::pr_temp_sensitivity` / 测试：`tests/test_pr_sensitivity.py`

```
对 γ ∈ {−0.003, −0.004, −0.005} /℃：
  期望PR(γ) = 白天 POA 加权平均 [ (1 + γ·(T_mod − 25)) · η_inv · (1 − loss_sys) ]
  ΔPR(γ)   = (期望PR(γ) − 期望PR(−0.004)) × 100     （百分点）
  spread_pp = (期望PR(−0.003) − 期望PR(−0.005)) × 100
```
- 目的：量化"温度系数假设"不确定性对 PR 结论的影响（只做离线灵敏度，不改主口径）。
- 单调性：γ 越负、组温越高折减越强 → 期望 PR 越低（实测单调成立）。
- 实测全年合成数据：期望PR −0.003→0.9027、−0.004→0.8899、−0.005→0.8772；spread≈2.54 百分点；`n_samples=3890`。
- **不可得口径（v0.1.33）**：缺 `module_temp` / `poa`、空输入、全夜间（无白天有效样本）、或数据全 NaN → **不可得**，
  返回 `gamma_* = None`、`spread_pp = None`、`n_samples = 0`、`available = False`、`delta_pp_vs_base = {}`；
  不再返回全 0 字典（此前看板把 `spread_pp=0.0` 当「灵敏度 0.00 百分点」正常展示，与实测为 0 无法区分）。
  可用时（有白天有效样本）`available = True`，数值与上表一致。看板 Tab3：`available` 为 False 时显示提示不显示 0.00 KPI。

---

## 3. 异常诊断

原文件：`src/anomaly.py::detect_wind` / `detect_pv` / 测试：`tests/test_anomaly.py`

- **禁止使用 true_label 作为特征**（`test_does_not_use_true_label_feature` 验证：删除 true_label 后结果不变）。
- 规则：
  - shutdown：`status==2` 或（功率≈0 且风速≥切入且转速≈0）。
  - curtailment：`status==1`。
  - sensor_drift：状态正常但风速-转速关系不一致（`ws_resid>1.5`）或残差显著为负；光伏为 GHI 超晴空期望或**温度归一化产额比** `ratio<0.90`。
  - underperform：降容 `status==3` 或残差/PR 显著低于基准。
- **IsolationForest**：对 `[残差, 风速, 功率, 转速/PR, ...]` 多维打分，`score∈[0,1]`，>0.85 兜底为未知异常。

### 3.0 误报控制：光伏温度归一化产额（v0.1.12）

原文件：`src/anomaly.py::detect_pv`（yield_ratio）/ `config.PV_DRIFT_YIELD_RATIO` / 测试：`tests/test_false_positive.py`

```
derate_i = 1 + γ·(T_mod,i − 25)，γ=−0.004/℃（clip 0.5~1.1）
k        = median( dc_yield_i / derate_i )   ，仅在「正常状态白天」样本上校准
ratio_i  = dc_yield_i / (k · derate_i)        （温度归一化产额，≈1 表示与期望一致）
漂移判据：status==0 ∧ POA>100 ∧ ( GHI 超晴空期望 ∨ ratio < PV_DRIFT_YIELD_RATIO(0.90) )
```
- **动机**：高温时段组件温度折减使正常样本的原始 `dc_yield` 偏低，用固定阈值 `dc_yield<0.88·y_base`
  会把大量高辐照正常时段误判为漂移（实测 normal→drift 误报 52 条）。
- **效果**（全年合成数据，真实计算）：normal→drift 误报 **52→0**；光伏二分类
  P 0.959→**0.9967**、R 0.9254→**0.9315**、F1 0.9419→**0.9630**、Macro-F1 0.8993→**0.9273**、
  drift 召回 0.440→**0.480**（仍≤物理上限 0.503）；underperform 召回保持 1.0。
- 该改动**只用辐照与组件温度**，不使用 true_label；改进为真实计算，未放宽断言。

### 3.1 sensor_drift 判据与阈值（v0.1.5，阈值集中于 `config.py`）

**风电**（`detect_wind`）：
```
掩蔽式漂移: status==0 ∧ power≈0 ∧ wind_speed≥v_in ∧ rotor_rpm≈0   （真停机 status==2，故不误判）
斜坡式漂移: status==0 ∧ wind_speed≥v_in ∧ ( (power<0.9·P_rated ∧ ws_resid>DRIFT_WS_RESID_MPS)
                                          ∨ power−P_theo < −DRIFT_UNDERPERF_RATIO·P_rated )
其中 ws_resid = 测量风速 − 由转速反推的风速(正常运行样本插值)
```

**`ws_resid` 的插值口径（v0.1.36，经用户授权改 `anomaly.py` 的 `_interp_curve`）**：
```
对参考 x 的每个不同取值 u：  ȳ(u) = mean{ y_i : x_i = u }     （忽略 NaN）
ws_implied = interp(rotor_rpm, u(升序), ȳ(u))                  （np.interp 线性插值）
```
- 参考 x = `rotor_rpm` 有大量重复（满发 15.0 rpm 533 个点、6.0 rpm 178 个…），`np.argsort(x_ref)` 对相等元素
  的相对顺序**不保证跨平台一致**（Windows/Linux 排序实现不同）→ 同一 rpm 在不同平台插到不同 ws 值 →
  ws_resid 不同 → 3 条样本（2023-08-13 20:00 等）预测标签翻转 → 风电 drift 召回 **0.80（Win）/ 0.7943（Linux）**、
  F1 0.9823 / 0.9819（GitHub Actions 首个 CI run 52100028277 因此失败）。
- 修法：同一 x 的多个 y **先取均值**，再以唯一升序 x 插值 → 跨平台唯一结果。修复后 Windows 与 Linux 复现环境
  均为 F1 0.9823 / drift 0.80 / normal→drift 11 / sensor_drift 151；与 v0.1.35 之前的基线数值一致。
  回归测试：`tests/test_cross_platform_determinism.py`（同 x 取均值、顺序无关、NaN 容忍、全年指标）。
- 不改阈值、不改判据逻辑；仅让插值对参考点顺序/平台不敏感。
- `DRIFT_WS_RESID_MPS=1.5 m/s`：未满发时风速虚高（转速无法对应）的阈值。满发附近转速饱和，故仅在 `power<0.9·P_rated` 时启用，避免满发区误报。
- `DRIFT_UNDERPERF_RATIO=0.15`：残差低于 −0.15·P_rated 视为显著偏低。
- **可观测上限说明**：合成数据 175 条漂移中，31 条处于满发区（功率已饱和，传感器读数不影响功率），属物理不可观测；其余（斜坡 108 + 掩蔽 28 + 满发边缘 36）可观测。故风电 drift 召回理论可达约 0.80，无法更高。

**光伏**（`detect_pv`）：
```
漂移: status==0 ∧ poa>PV_DAY_POA_MIN ∧ ( ghi_excess>PV_DRIFT_GHI_EXCESS
                                       ∨ dc_yield < PV_DRIFT_DCY_RATIO·y_base )
其中 ghi_excess = 实测GHI / 晴空期望GHI；dc_yield = DC功率 / 参考发电量；y_base = 正常白天 dc_yield 中位
```
- `PV_DRIFT_DCY_RATIO=0.88`：产额（发电侧效率）低于 0.88·基准 → 判漂移。用 `dc_yield` 而非 PR，是为了**把漂移与欠性能区分开**：漂移时辐照传感器正偏使 PR 虚低但产额也低；欠性能时产额正常但逆变器效率低。
- `PV_UNDER_PR_MARGIN=0.20`：白天 PR 低于 `y_base−0.20` 判欠性能（由 0.15 收紧至 0.20，使光伏二分类 F1 0.920→0.942，减少把正常波动误判为欠性能）。
- `PV_UNDER_INV_EFF=0.85`、`PV_DAY_POA_MIN=100 W/m²`。
- **可观测上限说明**：175 条漂移中 87 条位于夜间（POA≈0，无发电信号），物理不可观测；故光伏 drift 召回上限约 0.50，无法达到 0.60。

### 3.4 缺可选诊断列时的降级口径（v0.1.27，经用户授权改诊断文件）

原文件：`src/anomaly.py::detect_wind` / `_mark_degraded` / 测试：`tests/test_missing_columns.py`

**原则**：缺列 ≠ 取 0 ≠ 取「正常」。任何依赖缺失列的判据必须显式跳过，并在结果里留下可见的降级标记。

| 缺失列 | 必须跳过的判据 | 仍可用的判据 | 降级标记 |
|---|---|---|---|
| `rotor_rpm`（风电） | 掩蔽式漂移（`power≈0 ∧ ws≥v_in ∧ rpm≈0 ∧ status==NORMAL`）；`ws_resid>1.5` 一致性判据；停机规则的转速分支 | 功率残差类漂移（`resid<−0.15·P_rated`）、状态码停机/限电/降容、残差欠性能 | `attrs["degraded"]` 含 `rotor_rpm` |
| `status`（风电） | 掩蔽式漂移（其前提 `status==NORMAL` 不可验证）；依赖状态码的限电/降容判据 | 功率残差类判据、功率≈0 且风速≥切入且转速≈0 的停机判据 | `attrs["degraded"]` 含 `status` |

- **为什么不能填默认值**：`_col(out,"rotor_rpm")` 缺列返回全 0，会被当成「转速=0」直接命中掩蔽漂移与停机分支。
  实测 2000 h 子集缺 `rotor_rpm` 时 normal→drift 误报 6→83；全年缺 `rotor_rpm` 时 F1 0.9823→0.9714、normal→drift 11→0（精度升但召回降，属可观测判据减少，**不是**修复带来的假提升）。
- **修后全年（缺 `rotor_rpm`，seed=42）**：precision 1.000、F1 0.9714、drift 召回 0.5829、normal→drift 0；完整列数据仍为 F1 0.9823、drift 召回 0.800、normal→drift 11（**逐行一致，未改口径**）。
- 缺 `status` 时：normal→drift 归零，但 `curtailment`/`underperform` 召回为 0（依赖状态码），F1 0.6133——属降级后的真实能力边界，**不做补偿性阈值**。
- **可见降级**：`detect_wind` 返回的 DataFrame `attrs["degraded"]` 列缺失列名；`pipeline` 写入结果键 `degraded`
  与 KPI `诊断降级字段`；CLI `analyze` 的 JSON 输出 `degraded`；看板 Tab1/Tab4 `st.warning`；HTML 简报顶部 `诊断降级` 提示块。
- 隔离策略：IsolationForest 特征在缺 `rotor_rpm` 时只用 `[resid, ws, power, ws_resid]` 四个可用维度；有 `rotor_rpm` 时保持原特征顺序 `[resid, ws, power, rpm, ws_resid]`，行为不变。

### 3.5 光伏缺可选诊断列的降级口径（v0.1.28，经用户授权改诊断文件）

原文件：`src/anomaly.py::detect_pv` / 测试：`tests/test_missing_columns_pv.py`

**缺陷（修复前，全年 seed=42）**：缺 `dc_power_kw` 时 `dc=0` → `dc_yield=0` → 产额漂移判据对正常白天样本全量触发
（normal→drift 3312、F1 0.4193）；缺 `module_temp` 时退回未温度归一化产额（normal→drift 120、F1 0.9194）。

**修法**：缺列 → 依赖该列的判据显式跳过 + `attrs["degraded"]` 标记；有完整列时逐行不变。

| 缺失列 | 跳过的判据 | 替代/保留 | 修后全年（该列缺失时） |
|---|---|---|---|
| `dc_power_kw` | 温度归一化产额漂移判据（`yield_ratio<0.90`）；逆变器效率欠性能判据（`inv<0.85`） | 欠性能基准 `y_base` 改用正常白天样本 PR 中位（0.9128）；保留 GHI 超晴空判据、PR 欠性能判据、状态码判据 | normal 误报 3312→**0**、F1 0.4193→**0.9429**、P **1.000**、drift 召回 0.5029→0.1086（仅剩 GHI 判据，19 条全为真漂移） |
| `module_temp` | 温度归一化产额判据（不可得，**不拿未归一化产额凑**） | 保留 GHI 超晴空判据、欠性能（PR/逆变器效率） | normal 误报 120→**0**、F1 0.9194→**0.9536**、P 0.9967、drift 召回 0.1086 |
| `ghi` | GHI 超晴空判据 | 保留温度归一化产额判据 | F1 **0.9630** 不变，drift 0.48→0.4743 |
| `inverter_status` | 状态码相关：停机状态分支、限电、降容；「状态正常」前提不可验证（按不排除处理，证据类判据照常） | 保留 GHI/产额漂移、PR 欠性能、逆变器效率、物理停机（白天 AC≈0） | 限电/降容召回 0，F1 **0.5199**（真实能力边界） |

- **降级模式 IF 阈值**：缺 `dc_power_kw` 或 `module_temp` 时 IsolationForest 只在少量可用维度上打分，尾部略高；
  未知异常兜底阈值由 `0.85` 收紧到 `0.95`（`if_thr = 0.85 if (has_dc and has_temp) else 0.95`），避免 15 条正常高辐照样本被误判为欠性能。
  **完整列时阈值仍为 0.85，指标不变（P 0.9967 / F1 0.9630 / drift 0.480 / normal→drift 0）。
- 可见降级链路与 §3.4 相同（`attrs["degraded"]` → pipeline `degraded`/KPI → CLI JSON → 看板 warning → HTML 提示块）。

评分类指标见 `src/metrics.py::binary_metrics`、`multiclass_metrics`、`confusion`。

### 3.6 无 true_label 时离线评估「不可得」口径（v0.1.31）

原文件：`src/pipeline.py::_assemble` / `src/cli.py::cmd_analyze` / `src/report.py::export_html_report` / `src/ui_tabs.py::tab_anomaly`
测试：`tests/test_no_label_metrics.py`

- **口径**：离线评估（P/R/F1/Macro-F1/混淆矩阵/按类 TP/FP/FN）依赖 `true_label`；真实上传数据通常没有真值 →
  这些指标 **不可得 = 未计算**，**不等于 0 分**。底层 `metrics.binary_metrics([],[])` 的空输入返回 0.0 不变（纯函数契约），
  只在**汇总/展示层**区分「不可得」与「零分」。
- **pipeline**：`eval_available = bool(metrics["binary"])`；无真值时 KPI `二分类F1` / `多分类MacroF1` = `None`，
  新增 KPI `离线评估` = `"不可得（缺 true_label）"`（有真值 `"可用"`）；结果字典新增 `eval_available`。
- **CLI `analyze`**：无真值时 JSON 的 `f1/precision/recall/macro_f1` 为 `null`，`eval_available: false`。
- **看板 Tab4**：无真值时 KPI 显示「不可得」并 `st.info` 说明（此前显示 0.000）；预测分布/分数时间线/损失照常。
- **HTML 简报**：无真值时「二、异常检测评估」显示「不可得」+ 缺 true_label 说明；
  KPI 中 `None` 值显示为「不可得」（不显示 `None`）；有真值时数值与修复前一致。
- **不受影响**：无真值时预测标签、异常记录数、损失/可恢复损失/月度报表照常计算；`true_label` 仍只用于离线评估，绝不作为特征。

### 3.2 异常按月汇总（v0.1.17）

原文件：`src/metrics.py::anomaly_by_month` / 测试：`tests/test_anomaly_month.py`

```
tab = crosstab( month(timestamp), pred_label )
各列（含 normal）之和 = 参与统计的记录数；NaT 时间行丢弃；缺失标签补 0 列。
```
- 用途：看板 Tab4 展示「异常按类别×月」分布，便于发现季节性异常聚集。
- 仅统计 `pred_label`（预测，非真值）；无 `pred_label`/`timestamp` 返回空表，不报错。

### 3.3 按类误报/漏报诊断（v0.1.22）

原文件：`src/anomaly.py::attribution_summary` / `attribution_frame` / 测试：`tests/test_attribution_panel.py`

```
对每个类别 c：TP=真为c且预测c；FP=真非c但预测c；FN=真为c但预测非c
召回率 = TP/(TP+FN)；精确率 = TP/(TP+FP)（分母 0 记 None）
```
- **红线**：仅用 `true_label` 作**离线评估对照**，禁止回流为检测输入特征。
- 无 `true_label`（上传真实数据常见）时，看板与 HTML 显示"跳过误报/漏报诊断"，不报错。
- 看板 Tab4 与 HTML「异常检测评估」小节均展示该表。

---

## 4. 损失与经济

原文件：`src/loss_econ.py::compute_wind_loss` / `compute_pv_loss` / 测试：`tests/test_loss_report.py`

```
L_i = max(E_theo,i − E_actual,i, 0)          （非负）
C_i = L_i · price                             （元）
```
- 风电 `E_theo`：分箱理论曲线插值。
- 光伏 `E_theo = E_ref · PR_design`，`PR_design` 取正常白天中位 PR。
- 按 `pred_label` 归因为 `loss_category`。
- 默认 `price=0.3949 元/kWh`（售前口径）。

**缺 `inverter_status` 时的 `PR_design` 降级口径（v0.1.35，经用户授权改 `loss_econ.py`）**：
- 缺陷（实测，seed=42 全年）：原实现 `status = out["inverter_status"] if 有列 else zeros` → 缺列时 `normal_day` = 全部白天样本
  （含限电/欠性能/停机）→ `PR_design` 从正常白天中位 **0.9128** 变成全白天中位 **0.9057** → 总损失 **161,330.9→152,391.2（−5.5%）**，且无降级标记。
- 修法：缺 `inverter_status` 时用**预测为 normal 的白天样本**的 PR 中位作降级基准（`pred_label` 来自检测，不读 `true_label`）；
  预测 normal 的白天样本 ≤5 时退回默认 0.8（不变）。返回的 loss DataFrame `attrs["degraded"]=["inverter_status"]`；
  pipeline 把 `loss_df.attrs["degraded"]` 并入统一 `degraded` / KPI `诊断降级字段`（去重）。
- 修后（缺状态码全年）：`PR_design` = **0.9155**（预测 normal 的白天点 3548 个），总损失 **164,746.3**（完整列 161,330.9，差 2.1%；修前 −5.5%）；
  无 `pred_label` 时退回全部白天样本（旧行为，仍安全不崩）。有 `inverter_status` 时逐项不变（161,330.9）。检测指标不变（缺状态码 F1 仍 0.5199）。

### 4.1 月度损失报表口径（v0.1.6）

原文件：`src/loss_econ.py::monthly_loss_report` / 测试：`tests/test_loss_report.py::test_monthly_loss_report_*`

```
按月分组 m：
  loss_kwh_m  = Σ loss_kwh            （该月非负损失电量之和）
  loss_yuan_m = Σ loss_yuan
  loss_rate_m = Σ loss_kwh / Σ theoretical_kwh   （与全局损失率同口径；理论=0 时记 0）
  top_category_m = argmax_cat ( Σ loss_kwh by loss_category )   （无损失记 "none"）
```
- 时间无效（NaT）行丢弃；只保留有有效 `timestamp` 的记录。
- 归因不重复：每条记录只有一个 `pred_label`，故按类别求和不会双计。
- 月度四项小数四舍五入后，月度电量之和与总损失相对误差 < 区区 1e-6 量级（实测约 4e-7），远小于 1% 验收线。

### 4.2 可恢复损失拆分（v0.1.19）

原文件：`src/loss_econ.py::recoverable_loss` / 测试：`tests/test_recoverable.py`

```
按 loss_category 拆分（电量与金额同源）：
  curtailment_kwh  = Σ loss_kwh (category=curtailment)     外部（电网调度），场站不可控
  underperform_kwh = Σ loss_kwh (category=underperform)    内部可修复
  drift_kwh        = Σ loss_kwh (category=sensor_drift)    内部可修复（计量/控制偏差）
  other_kwh        = total − 上述三项（含 shutdown 等，兜底非负）
  recoverable_kwh  = underperform_kwh + drift_kwh           «可挽回»部分
  金额同法，recoverable_yuan = underperform_yuan + drift_yuan
```
- 断言：四类之和 = 总损失（误差<1%）；`recoverable_kwh ≤ total_kwh`。
- **口径说明**：归因基于 `pred_label`（预测）而非真值，属售前估算；不改动既有总损失计算，只做拆分统计。

---

## 5. 报告

原文件：`src/report.py` / 测试：`tests/test_loss_report.py::test_export_html_report`
- 汇总 CSV（KPI）、异常清单 CSV（`pred_label!=normal`）、HTML 简报（含免责声明）。
- 顶部固定注明：**合成数据演示 / 售前估算口径，不构成运行考核依据**。

### 5.1 报告小节与新增导出（v0.1.14）
- `export_all(..., low_pr=None, quality=None)`：光伏传入 `low_pr` 时额外导出 `low_pr_<kind>.csv`。
- HTML 简报小节顺序：一 KPI → 二 异常检测 → 三 损失经济 → 四 损失明细 → 五 月度损失报表 →
  **六 风机质量与风资源（Weibull k/c、分箱覆盖率）** → **七 低 PR 日诊断** → 八 图表摘要。
- 无对应数据（如风电无 low_pr、光伏无 quality）时输出占位文本，不崩溃、不 KeyError。
- 所有表格经 `_table_html` 转义渲染，禁止 `\ufffd`。
- 测试：`tests/test_report_integration.py`（low_pr CSV、quality 小节、low_pr 小节、无数据安全、编码）。

### 5.2 数据质量报告（v0.1.15）
- `quality_csv_frame(quality)`：`QualitySummary` → 「指标/值」两列；缺失率展开为 `缺失率:<字段>`，
  状态分布展开为 `状态计数:<码>`，无状态字段则记「无状态字段」。
- `export_quality(df, quality, path)`：导出 UTF-8-SIG CSV，附「数据行数(df)」核对行。
- HTML 简报新增「一之二、数据质量」小节（缺失率表）；用 `data_quality` 参数（区别于 `quality`=风机质量 dict）。
- 测试：`tests/test_quality_report.py`（列结构、CSV 导出、HTML 片段、空安全、无状态字段）。

---

## 6. 数据接入（非公式，口径说明）

原文件：`src/io_utils.py::read_csv_robust` / `apply_column_aliases` / `clean_frame` / 测试：`tests/test_wind.py::test_read_csv_robust_*`、`tests/test_clean_robustness.py`
- 编码兜底顺序：`utf-8-sig` → `gbk` → `gb18030` → `utf-8(ignore)`（保证可读）。
- 分隔符嗅探：在文首 4096 字符内统计 `,` `;` `\t`，取出现最多者；全为 0 时用 `,`。
  **文件路径、bytes、类文件对象三条入口统一走「先读字节 → 解码 → 嗅探分隔符」**（v0.1.24 修复：
  此前路径分支直接 `pd.read_csv`，分号/制表符分隔的导出文件会被读成单列）。
- 列名规范化：去 BOM（`\ufeff`）与首尾空白。
- 中文表头映射：`COLUMN_ALIASES`（时间/时刻/风速/功率/辐照/组件温度/逆变器状态…）→ 标准英文列；
  **仅当目标英文列不存在时才映射**，避免覆盖同名列。
- 保守原则：本层只做「读得进、列名对齐」，不做单位换算与时区归一（见 README 已知局限）。

### 6.1 清洗计数口径（v0.1.24）

`io_utils.clean_frame` 返回 `(清洗后 DataFrame, QualitySummary)`，摘要显式计数、不静默丢行：

| 计数字段 | 含义 | 口径 |
|---|---|---|
| `n_records` | 记录数 | 清洗后保留行数 |
| `n_invalid_time` | 时间无效行 | 原始行数 − 时间可解析行数（`NaT` 被剔除） |
| `n_duplicates` | 重复行 | 时间可解析行中按 `[timestamp, turbine_id/plant_id]` 去重删掉的行数 |
| `n_invalid_numeric` | 数值无效置NaN数 | **时间有效行**里测量列非数值文本转 `NaN` 的单元格数 |
| `n_out_of_range` | 越限置NaN数 | 数值列超出物理边界后置 `NaN` 的单元格数 |

- 时间解析用 `pd.to_datetime(..., errors="coerce", format="mixed")`：同列混用 `-` / `/` 格式也能逐条解析；
  无法解析的为 `NaT`，按其原始行计 `n_invalid_time` 后剔除。
- 数值列（`NUMERIC_COLS`：风速/功率/桨距角/转速/环境温度/GHI/POA/组件温度/直流/交流/状态码）统一 `pd.to_numeric(errors="coerce")`：
  `"8.5"` 这类字符串数字正常转 float；`"bad"` / `"--"` 等置 `NaN` 并计入 `n_invalid_numeric`，**不得静默当 0**。
- 缺失率 = 清洗后（时间有效、去重、越限置 NaN 后）每列 `NaN` 占比，分母是保留下来的有效行数。
- `QualitySummary.as_dict()` 与 `report.quality_csv_frame()` 均新增「时间无效行」「数值无效置NaN数」两行（旧键不变）。

### 6.2 缺失值填充与未知损失口径（v0.1.32）

原文件：`src/io_utils.py::fill_missing` / `src/loss_econ.py::_finalize` / `loss_summary` / 测试：`tests/test_missing_gap.py`

**缺陷（实测，seed=42）**：`fill_missing` 对整列做线性插值并两端外推 → 年数据中一段 10 h 功率缺失
（2000 h 样本 index 10..19）被填成 1263→1037 kW 的直线斜坡，插入功率曲线拟合与残差后被识别为大量漂移/欠性能：
normal→漂移等误报由 296 条涨到 **1311 条**、总损失 **158,017 → 1,358,862 kWh（约 8.6 倍）**、F1 形状崩塌；
同样 10 h 若不填而直接按 0 算实际电量，`loss = theo − 0 = theo` 也是 100% 虚高；全 NaN 的 AC → 损失 47,882 kWh。

**修法**：
```
fill_missing(df, cols, method="interpolate", max_gap=2)
  连续内部缺口长度 ≤ max_gap → 线性插值
  连续缺口 > max_gap / 首部 / 尾部 → 保留 NaN（未知，不猜）
  max_gap=None → 旧行为（全量插值 + 两端外推）
loss_finalize(theo, actual):
  known = isfinite(theo) & isfinite(actual)
  loss_kwh = max(theo − actual, 0)  when known, else NaN（未知，不确定 ≠ 0）
  loss_yuan = loss_kwh × price
loss_summary: 求和跳过 NaN；`未知损失行数` = NaN 损失的行数；
  损失率分母 = 仅损失已知行的 theoretical_kwh（分子分母同口径）；总损失/金额为已知行的和。
```
- **修后 2000 h + 10 h 功率缺口**：总损失 157,633.3（基线 158,017.8，−0.24%）、异常 296（=基线）、F1 0.9732（=基线）、
  缺口 10 行 `loss_kwh` = NaN 且 `未知损失行数=10`；**修复前为 1,358,862 kWh / 1311 异常**。
- **修后 500 h 光伏 + 10 h AC 缺口**：损失 4,123.8（基线 4,202.2）；**全 NaN AC**：总损失 0、未知行数 50、不再报 47,882。
- **短缺口不变**：≤2 h 内部缺口仍线性插值（`tests/test_wind.py::test_fill_missing_interpolate` 通过）；**完整无缺失全年数据**：
  未知行数 0、风电 F1 0.9823 / 损失 505,553.0；光伏 F1 0.9630 / 损失 161,330.9（与基线一致）。
- **可见性**：pipeline 结果新增 `unknown_loss_rows`；`loss_summary["未知损失行数"]`；CLI JSON 同名字段；看板 Tab5 有未知行时 `st.warning`。
- **不适用**：`ffill` / `zero` 方法仍为旧行为（未改）；本口径只影响 `interpolate` 与损失汇总。

---

## 7. 光伏 PR 双口径对标（v0.1.7）

原文件：`src/validate_pv.py::compare_pr` / `daily_compare_pr` / `deviation_summary`
测试：`tests/test_validate_pv.py`

两套**相互独立**的口径（ref 不能复用 ours 的实现）：

```
ours（IEC 61724，按能量聚合）:
  pr_ours(日) = Σ_i AC_i / Σ_i (POA_i/1000 × P_cap)

ref（解析期望，不读 AC，只看辐照与温度）:
  derate_i = 1 + γ·(T_mod,i − 25)，γ = −0.004 /℃（clip 0.5~1.1）
  pr_ref,i = derate_i × η_inv × (1 − loss_sys)
  pr_ref(日) = 当日白天(POA>100) 的 pr_ref,i 按 POA 加权平均
```
- `η_inv = PV_INVERTER_EFF = 0.96`；`loss_sys = PV_SYSTEM_LOSS = 0.02`；`γ = PV_TEMP_COEFF = −0.004`。
- **两种对比口径**：
  - 日聚合（主验收，IEC 61724 能量口径）：合成数据 365 天，`mean_abs_diff=0.0105`、`p95=0.0308`、`max=0.0476`。
  - 逐小时（明细参考）：受 3% 实测噪声放大，`mean_abs_diff=0.0722`，仅用于看时点分布，不作验收。
- 假设与局限：ref 未含线损/污损/遮挡等细化损失，故代表"理想期望"，与实测的差含真实运行偏离；不是 PVsyst 级对标。
- 测试：`test_analytical_pr_is_independent`（改 AC 不影响 pr_ref，证明独立）、`test_daily_deviation_within_threshold`（<0.02）、列结构、空输入、CSV 导出。
