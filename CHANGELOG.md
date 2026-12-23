# Changelog

本文件记录《新能源场站 SCADA 性能评估与异常诊断平台》的版本变更。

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
