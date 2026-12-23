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

### 1.5 功率曲线拟合优度 R²
原文件：`src/metrics.py::r2_score_np` / 测试：`tests/test_wind.py::test_r2_perfect`

```
R² = 1 − Σ(P_actual−P_theo)² / Σ(P_actual−mean(P_actual))²
```

### 1.6 残差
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

### 2.3 逆变器效率
原文件：`src/pv_model.py::inverter_efficiency` / 测试：`tests/test_pv.py::test_inverter_efficiency`

```
η_inv = AC / DC     （DC>0，否则 NaN）
```

### 2.4 组件温度修正（合成模型）
原文件：`src/synth_data.py::generate_pv_dataframe`

```
T_mod ≈ 20 + 0.028·POA + 季节项
DC_theory = P_cap · (POA/1000) · (1 + γ·(T_mod − 25))
γ = −0.004 /℃
```

---

## 3. 异常诊断

原文件：`src/anomaly.py::detect_wind` / `detect_pv` / 测试：`tests/test_anomaly.py`

- **禁止使用 true_label 作为特征**（`test_does_not_use_true_label_feature` 验证：删除 true_label 后结果不变）。
- 规则：
  - shutdown：`status==2` 或（功率≈0 且风速≥切入且转速≈0）。
  - curtailment：`status==1`。
  - sensor_drift：状态正常但风速-转速关系不一致（`ws_resid>1.5`）或残差显著为负；光伏为 GHI 超晴空期望或产额 `dc_yield<0.88·y_base`。
  - underperform：降容 `status==3` 或残差/PR 显著低于基准。
- **IsolationForest**：对 `[残差, 风速, 功率, 转速/PR, ...]` 多维打分，`score∈[0,1]`，>0.85 兜底为未知异常。

评分类指标见 `src/metrics.py::binary_metrics`、`multiclass_metrics`、`confusion`。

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

---

## 5. 报告

原文件：`src/report.py` / 测试：`tests/test_loss_report.py::test_export_html_report`
- 汇总 CSV（KPI）、异常清单 CSV（`pred_label!=normal`）、HTML 简报（含免责声明）。
- 顶部固定注明：**合成数据演示 / 售前估算口径，不构成运行考核依据**。

---

## 6. 数据接入（非公式，口径说明）

原文件：`src/io_utils.py::read_csv_robust` / `apply_column_aliases` / 测试：`tests/test_wind.py::test_read_csv_robust_*`
- 编码兜底顺序：`utf-8-sig` → `gbk` → `gb18030` → `utf-8(ignore)`（保证可读）。
- 分隔符嗅探：在文首 4096 字符内统计 `,` `;` `\t`，取出现最多者；全为 0 时用 `,`。
- 列名规范化：去 BOM（`\ufeff`）与首尾空白。
- 中文表头映射：`COLUMN_ALIASES`（时间/时刻/风速/功率/辐照/组件温度/逆变器状态…）→ 标准英文列；
  **仅当目标英文列不存在时才映射**，避免覆盖同名列。
- 保守原则：本层只做「读得进、列名对齐」，不做单位换算与时区归一（见 README 已知局限）。
