# AGENTS.md — 编码纪律

本仓库遵循以下工程纪律，所有自动化代理与开发者必须遵守。

## 1. 编码规范
- 所有源码文件使用 **UTF-8** 编码；中文注释与字符串不得出现 `\ufffd` 乱码。
- **禁止使用 PowerShell 的 `Set-Content` / 批量替换** 修改含中文的源文件；一律使用编辑器/补丁工具（apply_patch / edit）精确修改。
- 修改源文件后，必须运行 `python -m compileall src app.py` 确认无语法错误。
- 单个源码文件建议 **≤ 400 行**，超长需模块化拆分；不要反复整读大文件。

## 2. 测试要求
- 核心逻辑必须离线可测，测试不依赖浏览器 / Streamlit 服务。
- 提交前运行 `pytest -q`，必须全绿；用例数 ≥ 30。
- 新增功能需补充对应测试，覆盖边界条件。

## 3. 依赖约束
- 技术栈仅限：Python 3.11+、pandas、numpy、scipy、scikit-learn、plotly、streamlit、pytest、PyYAML。
- 禁止引入 torch / tensorflow / xgboost 等重型依赖。

## 4. 项目边界
- 本项目为独立项目，**禁止修改 `pv-calc` 目录**，禁止整仓扫描无关项目。
- 不主动 `git push`，不创建远程 Release。
- `true_label` 仅用于离线评估，**禁止作为模型输入特征**。

## 5. 数据与口径
- 合成数据必须可复现（固定随机种子）。
- 报告与看板顶部必须保留免责声明：**合成数据演示 / 售前估算口径，不构成运行考核依据**。
