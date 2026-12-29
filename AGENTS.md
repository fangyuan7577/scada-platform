# AGENTS.md · scada-platform 项目专属约束

> 通用协作纪律（编辑 / 编码铁律 / 验证 / 缺陷 / Git）见工作区根 `AGENTS.md`，会自动加载，本文件不再重复。
> 本文件只写「本项目专属」内容与差异。

《新能源场站 SCADA 性能评估与异常诊断平台》：Streamlit **五页签**看板 + Python 计算库。

## 1. 专属约束

- **禁止修改 `pv-calc`、`wss-capopt` 等其他仓库**；禁止整仓扫描无关项目。
- **`true_label` 仅用于离线评估，禁止作为模型输入特征**。
- 单个源码文件建议 ≤ 400 行，超长需模块化拆分。
- 测试：`.venv\Scripts\python.exe -m pytest -q`（当前 **353 passed + 1 skipped**；用例数 ≥ 30）。核心逻辑离线可测，不依赖浏览器 / Streamlit 服务。
- 运行环境：项目内 `.venv` 是 **Python 3.12**；锁定的 numpy/scipy/scikit-learn 要求 ≥3.12，Dockerfile 镜像与 setup.bat 检查已同步 3.12。
- 改指标/口径/文档数字后跑 `tests/test_docs_consistency.py`：它会重算 README §7 指标表并与代码比对，不一致即失败。
- **升版本必须同步 `PROJECT_STATE.md` 的版本号**：`tests/test_docs_consistency.py` 会断言 `PROJECT_STATE.md` 含当前 `__version__`，只改 `src/__init__.py` 不改 PROJECT_STATE.md 会导致 CI 失败。
- 提交前哨兵：`.venv\Scripts\python.exe scripts\check_encoding.py`（全仓文本 UTF-8、无 `\ufffd`/私用区）；CI 同款步骤见 `.github/workflows/ci.yml`。

## 2. 技术栈与依赖

- 仅限：Python 3.12+（依赖锁定版本要求 ≥3.12；当前环境 3.12）、pandas、numpy、scipy、scikit-learn、plotly、streamlit、pytest、PyYAML。
- 禁止 torch / tensorflow / xgboost 等重型依赖。

## 3. 数据与口径

- 合成数据必须可复现（固定随机种子）。
- 报告与看板顶部必须保留免责声明：**合成数据演示 / 售前估算口径，不构成运行考核依据**。
- **看板实为五页签**（数据概览 / 评估 / 异常 / 损失 / 报告）；文档中若出现「六页签」为过期表述，以五页签为准。
