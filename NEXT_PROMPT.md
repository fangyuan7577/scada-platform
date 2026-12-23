# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.15）：数据质量报告已落地（CSV + HTML 小节 + 看板下载），165 测试全绿。
> 摩擦点：①`export_html_report` 的 `quality` 与 `data_quality` 语义冲突导致一次 AttributeError——**同名参数承载不同语义时必须拆开命名**。
> ②编辑 app.py 时一次 apply_patch 把两行粘一起导致语法错——**改完必须立即 compileall**。删除已完成项，只留 1 个主目标。

## 唯一主目标
**工程化：Docker 与一键启动脚本可用性校验 + README 本地化**（优先级 7 收尾）。
现状：有 `Dockerfile` 但未验证可构建；`scripts/setup.bat`/`run_app.bat` 未做存在性校验。

## 验收标准（可量化）
1. 校验并修正 `Dockerfile`：基于 python:3.11-slim，`COPY requirements.txt` 后安装、`EXPOSE 8501`、
   `CMD streamlit run app.py`；用 `dockerfile` 语法自检（无 docker 时用 Python 静态检查关键字齐全）。
2. 新增 `tests/test_packaging.py` ≥4 用例：Dockerfile 含必需指令、requirements 锁定版本、脚本文件存在且非空、
   `pyproject/入口` 一致性（若无可跳过）。
3. README 增「Docker 运行」小节（`docker build -t scada . && docker run -p 8501:8501 scada`）。
4. `pytest -q` 全绿且用例数 ≥ 169；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
5. **不要求真的 docker build**（本机可能无 docker）；以静态断言为准，如检测到 docker 可用则实际 build（可选）。

## 次目标（最多 2 个）
- 次 1：`.dockerignore` 确认含 .venv/__pycache__/reports。
- 次 2：`scripts/setup.bat` 增 python 版本检查（≥3.11）提示。

## 已知风险
- 本机可能无 docker：不得把"能否 build"写成硬验收，否则误报失败。
- 只增测试与文档，不改业务代码，避免牵动指标。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义与门槛再实施。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
