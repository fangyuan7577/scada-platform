# NEXT_PROMPT — 下一轮唯一目标

> 本轮复盘（v0.1.17）：异常按月汇总已落地，Tab4 增汇总表与清单下载，176 passed + 1 skipped。
> 摩擦点：①`PROJECT_STATE.md` 的 5.x 小节编号随轮次累积易错，本轮用脚本统一重排（以后每轮末都应重排一次）。
> ②`ui_tabs.py` 新增调用前要确认已 import 对应模块（本轮补了 metrics 导入）。删除已完成项，只留 1 个主目标。

## 唯一主目标
**CLI 命令行入口**：新增 `python -m src.cli` 支持 `synth` / `analyze` / `report` 三个子命令，
便于无 GUI 环境下批量跑数与导出（优先级 7 收尾，提升可交接性）。

## 验收标准（可量化）
1. 新增 `src/cli.py`（argparse，无第三方 CLI 依赖）：
   - `synth --kind wind|pv|all --hours N --out DIR`
   - `analyze --kind wind|pv --csv PATH [--price P]`：打印 F1/Macro-F1/损失摘要（JSON 或人读）；
   - `report --kind wind|pv --csv PATH --out DIR [--price P]`：调用 pipeline + report.export_all 导出到 DIR。
2. 三个子命令在合成数据上真实跑通：`analyze` 输出含 `f1`、`loss_kwh`；`report` 生成 summary/anomaly/html 文件。
3. `pytest -q` 全绿且用例数 ≥ 180；`compileall`、无 `\ufffd`；风电 F1≥0.982、光伏 F1≥0.963、损失不变。
4. 新增 ≥4 测试（argparse 解析、analyze 返回结构、report 文件生成、非法参数退出码非 0）。

## 次目标（最多 2 个）
- 次 1：README「运行命令」补 CLI 用法。
- 次 2：docs/FORMULAS.md 无需改（CLI 非公式）。

## 已知风险
- CLI 不得把执行逻辑复制一份：**必须复用 `pipeline` 与 `report`**，避免双份口径漂移。
- 用 `main(argv)` 形式便于测试（避免 `sys.argv` 全局耦合）。
- 不改任何计算逻辑。

## 禁止事项（硬约束，不得删除）
- 不修改 `pv-calc`；不整仓扫描无关目录；单文件 > 400 行先拆分或局部读。
- 中文源码 UTF-8；禁止 PowerShell 批量替换/Set-Content 改中文；禁止 `\ufffd`；核对编码用 Python 读字节，不用 PowerShell 管道。
- **禁止用 true_label 作为异常检测输入特征（仅可做离线评估对照）。**
- 不主动 git push、不自动发 Release（默认只本地 commit）。
- 测试不全绿不进入下一功能；失败只输出摘要并自修，最多 3 轮。
- 指标必须真实计算，禁止硬编码完美 F1 / 零损失 / 零偏差。
- 不引入 torch / tensorflow / xgboost 等重依赖；CLI 仅用标准库 argparse。
- 只开 1 个主目标；涉及"精度/覆盖率"指标先写清定义与门槛再实施。
- `.bat` 一律纯 ASCII；PROJECT_STATE 的 5.x 编号每轮末用脚本重排。
- 不再为提升光伏 drift 召回放宽阈值（已近物理上限）。
