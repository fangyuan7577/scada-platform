# NEXT_PROMPT — 下一轮唯一目标

> 复盘（v0.1.35 收尾）：第四轮三轮更新完成——v0.1.33 PR 温度灵敏度不可得时不再返回全 0、
> v0.1.34 风电缺 status 时稳健拟合功率曲线、v0.1.35 光伏缺 inverter_status 时损失基准 PR_design 不再把缺失当「全部正常」；
> 338 passed + 1 skipped，本地 3 个提交（bd9198a / 43f7795 / dcc5d62），未 push。
> 用户已授权缺陷类改动（core 文件 loss_econ.py / wind_model.py / pv_model.py / anomaly.py / io_utils.py 等可改，
> 须在说明写「本次经授权改动了 `<文件>`」）；正常口径/阈值变更仍需另行取得授权。
> 摩擦点：①探针先量化「修复前 vs 修复后」再写测试；②改缺失值语义要全链核对（attrs/结果字典/KPI/CLI/看板/报告）；
> ③稳健拟合不能用默认索引假设（已测乱序/重复/非零索引起点）；④PowerShell 内联 Python 易解析坏，探针一律写成 `.py` 文件。

## 唯一主目标
**CLI `analyze` / `report` 缺必需列时不得「成功退出并给出一套看似正常的假结果」。**
现状：看板有 `ui_guard.check_analysis_inputs` 前置阻断（缺必需列 → 不分析），但 `src/cli.py::_read_input` 只做
`IO.read_csv_robust → IO.clean_frame`，**不调用 `validate_schema`**。实测：200 h 风电 CSV 去掉 `power_kw` 列后
`python -m src.cli analyze --kind wind --csv ...` 仍然 **exit 0**，输出 `{"f1":0.0,"precision":0.0,...,"eval_available":true,"loss_kwh":0.0,"degraded":["power_kw"]}`——
用户看到的是「JSON 成功 + 全是 0」而不是「缺必需列，无法分析」；`report` 同理会生成一份空报告并 exit 0。

## 验收标准（可量化）
1. `analyze` / `report` 在 CSV 缺 `REQUIRED_COLS`（wind: timestamp/wind_speed/power_kw；pv: timestamp/poa/ac_power_kw）时
   返回**非 0 退出码**（沿用 `main` 的失败约定：2），stdout 输出 `{"status":"error","error":...}` 且 error 文本含缺失列名；
   **不**输出 f1/loss 之类的「结果 JSON」，不写出 summary/anomaly/html 报告文件。
2. 正常 CSV 行为不变：`tests/test_cli.py` 现有用例全部通过；`analyze` 的 `records/f1/loss_kwh/degraded` 等字段不变。
3. 复用现有 `io_utils.validate_schema`（不要另写一套必需列判断）；空 CSV / 只有表头 / 非 CSV 等既有错误路径不受影响。
4. 新增 ≥5 测试（wind 缺必需列、pv 缺必需列、report 缺列不产文件、正常 CSV 回归、错误 JSON 字段/退出码）；
   `pytest -q` 全绿且 ≥343 passed；`compileall`、`scripts/check_encoding.py` OK；风电/光伏指标与损失不变。

## 次目标（最多 2 个）
- 次 1：`README` §6.3 CLI 小节注明「缺必需列 → exit 2，错误 JSON」；`src/cli.py` 顶部 docstring 同步。
- 次 2：CHANGELOG / PROJECT_STATE / README / AGENTS 用例数同步；`FORMULAS.md` 若涉及「数据接入口径」则补一行（非公式）。

## 已知风险
- `main()` 已用 `try/except` 把任何异常转成 `{"status":"error"}` + exit 2；在 `_read_input` 里 `raise ValueError(f"缺少必需列：{...}")`
  即可复用，但 `cmd_*` 不要自行 swallow。
- 不要放宽看板 `ui_guard` 的语义；不要把缺列当可降级的「可选列」（`power_kw`/`poa` 等是必需列）。
- `tests/test_cli.py::test_analyze_missing_file_nonzero` 断言错误时 exit 2；新路径保持同一约定。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc` / `wss-capopt` 等其他仓库；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`/私用区；核对编码用 `scripts/check_encoding.py`。
- **禁止用 true_label 作为异常检测输入特征（仅可离线评估对照）。**
- 不主动 git push、不自动发 Release/tag（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖。
- `.bat` 一律纯 ASCII；改 Markdown 标题后读回确认换行；`PROJECT_STATE.md` 的 5.x 标题每轮末脚本重排。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限 0.503）。
- **核心诊断/评估口径文件改动仅限用户已授权的缺陷修复；正常口径/阈值变更仍需另行取得授权。**
