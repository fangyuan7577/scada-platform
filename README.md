# PowerPath Operate · 新能源场站 SCADA 性能评估与异常诊断平台

> 🧭 PowerPath 家族导航见 [powerpath-core/docs/FAMILY.md](https://github.com/fangyuan7577/powerpath-core/blob/main/docs/FAMILY.md)。

> ⚠️ **合成数据演示 / 售前估算口径，不构成运行考核依据。**

一个本地可运行、可测试、可展示的风光 SCADA 性能评估与异常诊断平台。内置**可复现的合成数据生成器 + 已知故障注入**，用于跑通全流程并量化异常检测效果；无真实 SCADA 数据也可完整体验。

---

## 1. 项目定位与边界

- **定位**：面向风光场站的性能评估（风电功率曲线 / 光伏 PR）与异常诊断（限电、停机、欠性能、传感器漂移）演示平台，附带损失电量与经济收益估算、交互看板与报告导出。
- **边界**：
  - 仅用于**方法演示、售前估算与辅助诊断**，不替代专业运行考核与结算系统。
  - 所有示例数据均为**合成数据**，非真实 SCADA。
  - 未实现精细尾流模型、复杂 POA 辐照模型、深度学习诊断。

---

## 2. 架构图

```mermaid
flowchart TD
    A[合成数据生成器<br/>synth_data.py] --> B[数据接入与清洗<br/>io_utils.py]
    U[上传 CSV] --> B
    B --> C{场站类型}
    C -->|风电| D[风电评估<br/>wind_model.py]
    C -->|光伏| E[光伏评估<br/>pv_model.py]
    D --> F[异常诊断<br/>anomaly.py]
    E --> F
    F --> G[损失与经济<br/>loss_econ.py]
    F --> H[评估指标<br/>metrics.py]
    G --> I[报告导出<br/>report.py]
    H --> I
    D --> J[Streamlit 看板<br/>app.py]
    E --> J
    F --> J
    G --> J
    I --> J
    subgraph 编排
      K[pipeline.py] -.-> D & E & F & G & H
    end
```

数据流：`生成/上传 → 清洗 → 场站评估 → 异常诊断 → 损失估算 → 指标 → 报告/看板`。

---

## 3. 目录说明

```
scada-platform/
├── AGENTS.md            # 编码纪律
├── README.md            # 本文件
├── CHANGELOG.md         # 变更记录
├── requirements.txt     # 依赖（版本锁定）
├── Dockerfile           # 容器化
├── .gitignore           # 忽略 .venv/ 等
├── app.py               # Streamlit 看板
├── .venv/               # 项目内虚拟环境（依赖装在这里，不入库）
├── scripts/
│   ├── setup.bat        # 建 venv + 装依赖 + 生成数据
│   ├── run_app.bat      # 用 .venv 启动看板
│   └── py.bat           # 用 .venv 执行任意命令
├── src/
│   ├── config.py        # 全局配置与物理参数
│   ├── synth_data.py    # 合成数据 + 故障注入
│   ├── io_utils.py      # 清洗与质量摘要
│   ├── metrics.py       # 容量因子/PR/异常指标
│   ├── wind_model.py    # IEC 分箱与功率曲线
│   ├── pv_model.py      # PR/理论发电量/逆变器效率
│   ├── anomaly.py       # 规则 + IsolationForest 诊断
│   ├── loss_econ.py     # 损失电量与金额
│   ├── report.py        # CSV/HTML 报告导出
│   └── pipeline.py      # 端到端编排
├── tests/               # pytest（当前 343 passed + 1 skipped，见第 6.2 节命令）
├── data/                # 生成的 CSV
├── reports/             # 导出的报告（运行时生成）
└── docs/FORMULAS.md     # 公式与源码/测试对照
```

---

## 4. 数据字段说明

### 风电 `data/sample_wind.csv`
| 字段 | 含义 | 单位 |
|---|---|---|
| timestamp | 时间（逐小时） | - |
| turbine_id | 风机编号 | - |
| wind_speed | 风速（含传感器漂移注入） | m/s |
| power_kw | 有功功率 | kW |
| pitch_deg | 桨距角 | ° |
| rotor_rpm | 转速 | rpm |
| ambient_temp | 环境温度 | ℃ |
| status | SCADA 状态码（0 正常/1 限电/2 停机/3 降容） | - |
| true_label | 真实标签（仅评估，禁作特征） | - |

### 光伏 `data/sample_pv.csv`
| 字段 | 含义 | 单位 |
|---|---|---|
| timestamp | 时间（逐小时） | - |
| plant_id | 电站编号 | - |
| ghi | 水平面总辐照（含漂移注入） | W/m² |
| poa | 倾斜面辐照 | W/m² |
| module_temp | 组件温度 | ℃ |
| dc_power_kw | 直流功率 | kW |
| ac_power_kw | 交流功率 | kW |
| inverter_status | 逆变器状态码（同 status 语义） | - |
| true_label | 真实标签（仅评估） | - |

`true_label` 枚举：`normal / curtailment / shutdown / underperform / sensor_drift`。

---

## 5. 公式与假设（详见 `docs/FORMULAS.md`）

- **风电容量因子** `CF = ΣP / (P_rated × N_h)`；**等效满发小时** `E = ΣP / P_rated`。
- **IEC 分箱**：0–25 m/s、步长 0.5 m/s；仅用正常运行样本（排除停机/限电）拟合；理论曲线取分箱中位数并单调化。
- **光伏参考发电量** `E_ref = POA(kWh/m²) × P_cap(kWp)`；**PR = E_ac / E_ref**（IEC 61724 口径，PR_ref=1）。
- **逆变器效率** `η = AC / DC`。
- **损失电量** `L = max(E_theoretical − E_actual, 0)`，理论口径：风电=分箱曲线插值；光伏=参考发电量×设计 PR。
- **金额** `C = L × price`，默认电价 **0.3949 元/kWh**（售前估算口径，可调）。

---

## 6. 环境与运行命令

**依赖安装在项目内的 `.venv/`（不污染全局环境，也不依赖任何外部运行时）。**

### 6.1 首次安装（Windows）

```bat
cd scada-platform
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```
或一键脚本：`scripts\setup.bat`（建 venv → 装依赖 → 生成数据）。

### 6.2 日常运行（推荐用 `.venv` 中的 Python）

```bat
:: 生成合成数据（固定随机种子，逐小时 8760 条）
.venv\Scripts\python.exe -m src.synth_data

:: 启动看板（浏览器打开 http://localhost:8501）
scripts\run_app.bat
:: 等价于： .venv\Scripts\python.exe -m streamlit run app.py

:: 运行测试
.venv\Scripts\python.exe -m pytest -q

:: 语法自检
.venv\Scripts\python.exe -m compileall src app.py
```

> 若系统 `python` 已具备全部依赖，也可直接用 `python -m ...`。
> Windows 下 `scripts\py.bat run -m pytest -q` 可在 `.venv` 中执行任意命令。
> Linux/macOS 用 `.venv/bin/python` 替换 `.venv\Scripts\python.exe` 即可。

### 6.3 CLI 命令行（无 GUI 环境）

```bash
.venv/Scripts/python.exe -m src.cli synth   --kind all --hours 8760 --out data
.venv/Scripts/python.exe -m src.cli analyze --kind wind --csv data/sample_wind.csv
.venv/Scripts/python.exe -m src.cli report  --kind pv   --csv data/sample_pv.csv --out reports
```
- `analyze` 打印 JSON（f1 / precision / recall / loss_kwh / loss_yuan）。
- `report` 导出 summary / anomaly / low_pr / html 到指定目录。
- CLI 复用 `pipeline` 与 `report`，不复制业务口径；失败返回退出码 2。
- 缺必需列（风电 `timestamp/wind_speed/power_kw`；光伏 `timestamp/poa/ac_power_kw`）时**直接失败**：
  返回退出码 2、输出 `{"status":"error","error":"...缺少必需列：<列名>"}`，不打印 f1/loss 结果，也不写出任何报告文件。
- 必需列存在但**整列无有效数值**（全 NaN / 全脏值 / 全越限）时同样**直接失败**：退出码 2、
  `{"status":"error","error":"...必需列无有效数值：<列名>"}`，避免把「没数据」当「零损失 / 假指标」。少量缺测仍照常分析。

---

## 7. 异常检测评估指标结果（内置合成数据，seed=42）

| 场站 | 二分类 Precision | 二分类 Recall | 二分类 F1 | 多分类 Macro-F1 |
|---|---|---|---|---|
| 风电 | 0.9915 | 0.9734 | **0.9823** | **0.9712** |
| 光伏 | 0.9967 | 0.9315 | **0.9630** | **0.9273** |

各类召回（风电）：normal 0.9985、curtailment 1.00、shutdown 1.00、underperform 1.00、sensor_drift 0.80。
各类召回（光伏）：normal 0.9995、curtailment 1.00、shutdown 1.00、underperform 1.00、sensor_drift 0.48。

> 上表由 `src.pipeline.run_wind_pipeline(SD.generate_wind_dataframe())` 与对应光伏流程实算得到，
> 数值随算法/阈值改动会变化；`tests/test_docs_consistency.py` 会重算并核对本表与代码一致。
> 传感器漂移最难识别，且受**物理可观测性上限**约束（风电满发区、光伏夜间样本无信号）：风电上限≈0.80（已达成）、
> 光伏上限≈0.503。指标为**真实计算**而非硬编码，`.venv` 锁定版本下可复现；阈值假设见 `docs/FORMULAS.md` 3.1。

---

## 8. 损失与经济结果摘要

| 场站 | 理论发电量 (MWh) | 总损失电量 (MWh) | 总损失金额 (元) | 损失率 |
|---|---|---|---|---|
| 风电 | 4937.95 | 505.55 | 199,642.99 | 10.24% |
| 光伏 | 1665.35 | 161.33 | 63,709.60 | 9.69% |

## 8.1 对标验证：光伏 PR 双口径偏差（`src/validate_pv.py`）

用**独立解析口径**交叉校验本平台 PR，量化偏差。两套口径：
- **ours**：`PR = AC电量 / (POA辐照量 × 装机容量)`（IEC 61724，按能量聚合）；
- **ref**：由物理参数推导的期望 PR = `温度修正 × 逆变器效率 × (1−系统损失)`，**不读取 AC 实测**，
  仅看辐照与组件温度（详见 `docs/FORMULAS.md` §7）。

| 口径 | 样本数 | 平均绝对偏差 | P95 绝对偏差 | 最大绝对偏差 |
|---|---|---|---|---|
| **日聚合（主验收，IEC 61724）** | 365 天 | **0.0105** | 0.0308 | 0.0476 |
| 逐小时·仅正常状态（`compare_pr` + 白天过滤） | 3400 h | 0.0252 | 0.0619 | 0.2433 |
| 逐时段·全部状态（`compare_pr` 原表，白天） | 3890 h | 0.0722 | 0.3899 | 0.9805 |

> 结论：日聚合口径平均偏差约 **1.05 个百分点**（< 2 个百分点门限），说明 PR 计算与理论期望一致。
> 逐时段偏差较大，源于合成数据 3% 的实测噪声在瞬时比值上被放大，且全部状态口径混入了故障样本，属预期。
> `daily_compare_pr` 只统计状态正常样本（与日聚合同口径）；`reports/pv_pr_deviation.csv` 为日聚合明细（365 天）。
> **所有数字为真实计算，未调参凑数；`tests/test_docs_consistency.py` 重算核对。**

## 9. 已知局限

- 合成数据非真实 SCADA，统计特性经简化，不能直接外推真实场站。
- 未做真实尾流模型、复杂 POA/遮挡精细辐照模型。
- 未使用深度学习，异常诊断为规则 + 统计阈值 + IsolationForest 组合。
- 电价口径简化为固定上网电价，未计入分时电价、补贴、考核罚款等。
- 传感器漂移识别召回偏低（尤其光伏），需更多特征/时序模型提升。
- **缺失值填充（v0.1.32）**：`fill_missing(interpolate)` 只填连续内部缺口 ≤2 行；更长的缺口保留 NaN（不线性插值伪造）。
  实测 2000 h 风电缺 10 h 功率，旧实现把总损失从 158,017 抬到 1,358,862 kWh、异常 296→1311；修后损失 157,633、异常 296、F1 与基线一致。
  `loss_econ` 对实测电量缺失的行把 `loss_kwh`/`loss_yuan` 记为 **NaN（不可得）**，汇总跳过该行并给出 `未知损失行数`，
  损失率分母只取损失已知的行；看板 Tab5 与 CLI JSON 均可见。完整无缺失数据的指标/损失与基线一致。
- `true_label` 仅用于离线评估，生产中不可得。**缺 `true_label` 时离线评估指标（P/R/F1/Macro-F1/按类 TP/FP/FN）为「不可得」**：
  pipeline KPI `二分类F1`/`多分类MacroF1` 为 `None`、新增 `eval_available`/`离线评估`；CLI JSON 四指标为 `null`；看板与 HTML 简报显示「不可得」——
  不再把「没算」显示成 0.0 / 0.0000（v0.1.31）。预测标签、损失与可恢复损失照常计算。
- 上传 CSV 只做**列名与时间列**的最低校验（`io_utils.validate_schema`）；不做单位/量纲/时区一致性校验，也不做跨文件对齐。
- 缺可选列已修复（v0.1.27 风电、v0.1.28 光伏、v0.1.30 逆变器效率）：对应判据显式跳过、不取默认值冒充，并在 `attrs["degraded"]` / `kpis["诊断降级字段"]` / CLI JSON `degraded` / 看板警告 / HTML 简报顶部提示块中**可见降级**：
  - 风电缺 `rotor_rpm`：掩蔽式漂移、转速-风速一致性判据、停机转速分支跳过（保留功率残差判据）——全年 F1 0.9823→0.9714、drift 召回 0.80→0.5829、normal→drift 11→0；
    缺 `status`：掩蔽漂移与状态码判据跳过（限电/欠性能不可识别，F1 0.6133）。
  - 光伏缺 `dc_power_kw`：产额漂移判据与逆变器效率判据跳过，欠性能基准改用正常白天 PR 中位——normal 误报 3312→0、F1 0.4193→0.9429、precision 1.000；缺 `module_temp`：温度归一化产额比不可得，只保留 GHI 超晴空判据——normal 误报 120→0、F1 0.9194→0.9536；
    缺 `ghi`：GHI 判据跳过（F1 0.963 不变）；缺 `inverter_status`：状态码判据跳过（限电/降容不可识别，F1 0.5199，属真实降级）。
  - 降级模式下 IsolationForest 的未知异常兜底阈值由 0.85 收紧到 0.95（只用少量可用维度打分时避免 15 条正常高辐照样本被误判为欠性能）。
  - 缺 `dc_power_kw` 时 `evaluate_pv.summary["逆变器效率均值"]` 为 `None`（看板显示「不可得」），「列存在但全夜间无有效值」仍为 0.0（v0.1.30）。
  - `pr_temp_sensitivity` 在缺 `module_temp` / `poa`、空输入、全夜间或全 NaN 时不再返回全 0：`gamma_*`/`spread_pp` 为 `None`、
    `n_samples=0`、`available=False`，看板 Tab3 显示不可得提示而非 0.00 百分点（v0.1.33）。
  - 风电缺 `status` 列：`evaluate_wind` 不再把限电/欠性能/停机样本直接纳入功率曲线拟合，改用残差迭代筛点的稳健拟合
    （`fit_robust_curve`，残差 < −0.15·P_rated 视为异常；不依赖 `true_label`），返回 `degraded=["status"]`；
    曲线与完整列曲线 max |Δ| 20.9→4.47 kW、内点 R² 0.9946（旧 0.9263）、损失 491,822→504,686（完整列 505,553）。
    缺状态码的能力边界不变：限电/降容/欠性能召回仍为 0（依赖状态码），F1 0.6133。有 `status` 时逐行不变（v0.1.34）。

  - 光伏缺 `inverter_status` 时损失 `PR_design` 不再把缺失当「全部正常」：改用预测为 normal 的白天样本 PR 中位（0.9155），
    总损失 152,391.2→**164,746.3**（完整列 161,330.9，差 2.1%；修前 −5.5%）；`loss_df.attrs["degraded"]=["inverter_status"]` 并入 pipeline `degraded`（v0.1.35）。

> **健壮性 / 无数据兜底**：看板经 `src/ui_guard.check_analysis_inputs` 前置校验——空表、缺必需列、无有效时间列等**阻断级问题**
> 会给出明确提示并停止分析（不白屏、不抛栈）；**必需列存在但整列无有效数值（全 NaN / 全脏值 / 全越限）也算阻断级**
> （提示缺哪一列，避免把「没数据」当「零损失 / 假指标」，与 CLI v0.1.38 判据一致）；
> 样本过少（<24 行）或时间跨度不足（<2 天）仅提示「结论仅供参考」但允许分析；
> 分析过程异常由 `try/except` 捕获并展示 `st.exception` 细节，不整页崩溃。

---

## 10. 交付物与契约

| 入口 | 说明 |
|---|---|
| `python -m src.synth_data` | 生成 `data/sample_wind.csv`、`data/sample_pv.csv` |
| `streamlit run app.py` | 五页签看板（数据概览 / 评估 / 异常 / 损失 / 报告；含月度损失报表下载） |
| `pytest -q` | 343 passed + 1 skipped（skip=本机无 docker 的实际构建） |
| `src.pipeline.run_wind_pipeline` / `run_pv_pipeline` | 返回统一字典，含 `monthly_report` 与光伏 `low_pr_diag` |
| `src.report.export_all` | 导出汇总 CSV / 异常清单 CSV / 月度损失 / 低 PR / HTML 简报 |
| `src.report.export_quality` | 导出数据质量报告 CSV |
| `src.validate_pv.daily_compare_pr` | 光伏 PR 双口径对标（日聚合偏差） |

## 10.1 Docker 运行

```bash
docker build -t scada-platform .
docker run -p 8501:8501 scada-platform
# 浏览器打开 http://localhost:8501
```

> 镜像基于 `python:3.12-slim`（锁定的 numpy 2.5.5 / scipy 1.18.1 / scikit-learn 1.10.0 要求 **Python ≥3.12**），
> 内置生成一份合成数据；该 `RUN python -m src.synth_data` 步骤**失败即构建失败**（不再 `|| true` 静默吞错）。
> `.dockerignore` 已排除 `.venv/`、`__pycache__/`、`reports/`。无 Docker 时可用 `scripts/setup.bat` + `scripts/run_app.bat`（Windows 本地）。

## 10.2 持续集成（GitHub Actions）

`.github/workflows/ci.yml` 在 push 到 `main` 与每个 pull request 上运行 `test` job：

1. `actions/setup-python@v5`（Python **3.12**，与 Dockerfile / setup.bat 一致）+ `pip install -r requirements.txt`；
2. `python -m compileall -q src app.py`；
3. `python scripts/check_encoding.py`（全仓文本 UTF-8、无 `\ufffd` / 私用区字符）；
4. `python -m pytest -q`。

> 只做本地静态与子进程校验（`tests/test_engineering_gates.py`），**不代表远端已跑过**；真实运行状态请在 GitHub Actions 页面查看。
> 首次推送后可在 README 补充 CI 状态徽章。

## 11. 许可

本项目采用 [MIT License](LICENSE)。

> 免责声明：内置数据为合成数据，结果仅用于方法演示与售前估算，不构成运行考核依据。
