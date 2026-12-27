# 贡献指南（Contributing）

感谢关注「PowerPath Operate · 新能源场站 SCADA 性能评估与异常诊断平台」。本项目定位为**方法演示、售前估算与辅助诊断**平台，所有示例数据均为合成数据，不构成运行考核依据（详见 README 顶部）。

## 开发环境

```bash
git clone https://github.com/fangyuan7577/scada-platform.git
cd scada-platform
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
```

> 运行环境为 Python 3.12；锁定的 numpy/scipy/scikit-learn 要求 ≥3.12。

## 运行与测试

```bash
# 运行 Streamlit 看板
scripts\run_app.bat

# 测试
.venv\Scripts\python.exe -m pytest -q
```

> 提交前请确保 `pytest` 全绿；改指标/口径/文档数字后必须跑 `tests/test_docs_consistency.py`（重算 README §7 指标表与代码比对）。
> 提交前哨兵：`.venv\Scripts\python.exe scripts\check_encoding.py`（全仓文本 UTF-8、无乱码）。

## 目录结构

| 路径 | 说明 |
|---|---|
| `src/config.py` | 全局配置与物理参数 |
| `src/synth_data.py` | 合成数据 + 故障注入（固定随机种子，可复现） |
| `src/wind_model.py` / `src/pv_model.py` | 风电 / 光伏评估 |
| `src/anomaly.py` | 规则 + IsolationForest 异常诊断 |
| `src/metrics.py` | 容量因子 / PR / 异常指标 |
| `src/loss_econ.py` | 损失电量与金额 |
| `src/pipeline.py` | 端到端编排 |
| `docs/FORMULAS.md` | 公式 ↔ 源码 ↔ 测试 追溯表 |
| `AGENTS.md` | AI 协作与本项目编辑纪律 |

## 代码规范

- 单个源码文件建议 ≤ 400 行，超长需模块化拆分。
- `true_label` 仅用于离线评估，禁止作为模型输入特征。
- 合成数据必须可复现（固定随机种子）。
- 报告与看板顶部必须保留免责声明：合成数据演示 / 售前估算口径，不构成运行考核依据。
- 修改任一公式/常数后，请同步更新 `docs/FORMULAS.md` 与对应测试。

## 提交与发版

- 提交信息建议用约定式前缀：`feat:` / `fix:` / `docs:` / `test:` / `chore:` / `ci:`。
- 版本号多处保持一致；发版流程见 `CHANGELOG.md` 与 `releases/`。

## 报告问题

请使用 Issue 模板，附上：复现步骤、输入数据样例（CSV 结构）、环境信息（Python/依赖版本）、看板或报告截图（如有）。
