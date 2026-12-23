# PROJECT_STATE — 项目当前状态（交接用）

> 更新于本轮迭代结束时。**易腐烂字段（HEAD / 用例数）交接前请用命令重新核对。**
> 核对命令：`git log --oneline -1`、`.venv\Scripts\python.exe -m pytest -q`

## 1. 项目定位

《新能源场站 SCADA 性能评估与异常诊断平台》：风光 SCADA 数据接入清洗 → 风电 IEC 分箱性能评估 →
光伏 PR 评估 → 异常诊断（规则 + IsolationForest）→ 损失与经济 → Streamlit 六页签看板 + 报告导出。
合成数据演示 / 售前估算口径，不构成运行考核依据。

## 2. 当前状态

| 项 | 值 |
|---|---|
| 版本 | `0.1.4`（`src/__init__.py::__version__`） |
| 分支 | `main`（本地领先 origin 若干提交，**未 push**，遵守"默认不推送"） |
| 测试 | **94 passed**，`pytest -q` 全绿 |
| 代码规模 | src 约 1850 行 + app.py 约 425 行，单文件均 < 400 行 |
| 依赖 | 项目内 `.venv/`（pandas 3.1.2 / numpy 2.5.5 / scipy 1.18.1 / scikit-learn 1.10.0 / plotly / streamlit / pytest） |
| 基线自检 | `compileall src app.py` 通过；中文源码无 `\ufffd` |

## 3. 关键指标（合成数据 seed=42，锁定版本，可复现）

| 场站 | 二分类 F1 | Macro-F1 | 损失电量 | 损失金额 |
|---|---|---|---|---|
| 风电 | 0.982 | 0.953 | 505,553.0 kWh | 199,642.99 元 |
| 光伏 | 0.920 | 0.884 | 161,330.9 kWh | 63,709.60 元 |

> 传感器漂移召回偏低（风电 0.70 / 光伏 0.44），属预期（数值与正常区间重叠），是已知可改进点。

## 4. 目录 / 关键文件

```
src/config.py        物理参数、单位、默认电价、标签枚举
src/synth_data.py    合成数据 + 5 类故障注入（固定种子）
src/io_utils.py      清洗、物理越限、质量摘要、validate_schema、read_csv_robust（本轮新增）
src/metrics.py       容量因子/等效满发/PR/二分类与多分类指标/混淆
src/wind_model.py    IEC 0.5m/s 分箱、理论曲线、残差、评估
src/pv_model.py      参考发电量、PR、日/月 PR、逆变器效率
src/anomaly.py       规则 + IsolationForest；禁 true_label 作特征
src/loss_econ.py     非负损失、按类型归因、日/月汇总、电价折算
src/report.py        汇总 CSV / 异常清单 CSV / HTML 简报
src/pipeline.py      端到端编排（_assemble 复用）
app.py               Streamlit 六页签看板
docs/FORMULAS.md     公式 ↔ 源码 ↔ 测试 对照表
```

## 5. 本轮（v0.1.4）做了什么

- 新增 `io_utils.read_csv_robust`：编码兜底（BOM/GBK/GB18030）+ 分隔符嗅探（`,` `;` `\t`）+ 列名规范化。
- 新增 `apply_column_aliases` + `COLUMN_ALIASES`：中文表头自动映射英文列（不覆盖同名列）。
- 看板 `load_csv_bytes` 改用健壮读取；Excel 导出 / GBK 中文表头 / 分号分隔均可直接上传。
- 新增 6 个 pytest 回归用例；指标与 v0.1.3 完全一致。
- 同步更新 CHANGELOG / docs/FORMULAS（新增「6. 数据接入」节）/ 版本号。

## 6. 验证方式

```powershell
cd D:\开发空间\scada-platform
.venv\Scripts\python.exe -m pytest -q                     # 应 94 passed
.venv\Scripts\python.exe -m compileall src app.py         # 应 exit 0
.venv\Scripts\python.exe -c "from src import io_utils as IO; print(IO.read_csv_robust(b'timestamp;wind_speed;power_kw\n2023-01-01,8,600\n'))"
.venv\Scripts\python.exe -m streamlit run app.py          # 看板
```

## 7. 已知局限（不要夸大）

- 合成数据非真实 SCADA，统计特性简化，不可外推真实场站。
- 未做真实尾流 / 精细 POA / 遮挡模型；未用深度学习。
- 电价简化为固定上网电价，未计分时、补贴、考核罚款。
- 数据接入只校验「列名 + 时间列」并做编码/分隔符兜底；**不做单位量纲换算、时区归一、跨文件对齐**。
- 缺可选列（风电 rotor_rpm、光伏 ghi/dc_power_kw）时对应判据降级跳过，检测能力下降但流程不中断。
- 传感器漂移召回偏低，是下一优先改进点之一。
