# NEXT_PROMPT — 下一轮唯一目标

> 复盘（v0.1.26 收尾）：三轮已完成——v0.1.24 数据清洗鲁棒性、v0.1.25 文档/口径一致性、
> v0.1.26 工程化门禁；241 passed + 1 skipped，本地 3 个 commit，未 push。
> 摩擦点：①测试读取 README 时须限定小节范围（§7 与 §8 的表都以「风电/光伏」开头，曾误抓损失表）；
> ②CI 里 `with:` 键名含连字符，遍历 steps 时要用 `s.get("with", {})`；③PowerShell 里内联 Python 含引号/反斜杠易被解析坏，
> 探针脚本一律先落盘成 `.py` 再用 `.venv` Python 执行。
> 只保留未完成项，下一轮只开 1 个主目标。

## 唯一主目标（需用户授权，未授权不得动）
**修复风电缺 `rotor_rpm` 列时的静默过度诊断**（已登记的待授权缺陷）。
现状：`src/anomaly.py::detect_wind` 用 `_col(out, "rotor_rpm")` 缺列时返回全 0，
掩蔽漂移判据 `power<=1 ∧ ws>=WIND_CUT_IN ∧ rpm<=0.5` 因此对「正常+低功率+有风」样本全量触发 →
README 声称的「缺可选列时判据降级跳过」与实现不符，属静默失效。

## 验收标准（可量化）
1. 缺 `rotor_rpm` 时掩蔽式漂移判据**显式跳过**（不把缺失当 0），其余判据不变；有 `rotor_rpm` 时行为与现状逐行一致。
2. 新增 ≥4 测试：缺列不误报（normal→drift=0）、有列时掩蔽漂移仍召回、`WS_RESID` 判据缺列同样跳过、全量指标不回归
   （风电 F1≥0.9823、drift 召回≥0.80、normal→drift≤11）。
3. 缺列时在返回值或摘要里给出**可见降级标记**（如 `degraded: ["rotor_rpm"]`），不静默。
4. `pytest -q` 全绿且 ≥245 passed；`compileall`、`scripts/check_encoding.py` OK；光伏指标不变。

## 涉及「需授权」文件（先取得用户明确同意再改）
- `src/anomaly.py`、`src/config.py`（阈值/默认行为），改动说明必须写「本次经授权改动了 `<文件>`」。
- 若未获授权：只可写复现测试（用 `pytest.mark.xfail(reason="待授权: ...")`，不得长期挂起）与文档记录，不改口径文件。

## 次目标（最多 2 个）
- 次 1：`docs/FORMULAS.md §3.1` 补「缺列降级」口径，与 README §9 对齐。
- 次 2：CHANGELOG / PROJECT_STATE / README 用例数同步，测试数写入 `tests/test_docs_consistency.py` 的守卫下限。

## 已知风险
- 修改掩蔽漂移条件可能影响全年 drift 召回（现 0.800 已近可观测上限）——必须逐行比对有列情况完全一致。
- 只改「缺列」分支，不要顺手调阈值或放宽光伏判据。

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
- **核心诊断/评估口径文件（`anomaly.py`、`wind_model.py`、`loss_econ.py`、`pv_model.py`、`metrics.py`、`config.py`、`validate_pv.py`）未获用户授权禁止改。**
