"""全局配置与常量。

集中管理路径、物理参数、业务假设，供合成数据、模型、看板复用。
所有假设以常量形式显式声明，并同步记录到 docs/FORMULAS.md。
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------
# 路径
# ---------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DOCS_DIR = ROOT_DIR / "docs"
REPORT_DIR = ROOT_DIR / "reports"

WIND_CSV = DATA_DIR / "sample_wind.csv"
PV_CSV = DATA_DIR / "sample_pv.csv"

# ---------------------------------------------------------------
# 通用
# ---------------------------------------------------------------
RANDOM_SEED = 42
N_HOURS = 8760  # 一年逐小时
START_DATE = "2023-01-01"

# ---------------------------------------------------------------
# 风电物理参数
# ---------------------------------------------------------------
WIND_RATED_KW = 2000.0   # 单台额定功率 kW
WIND_CUT_IN = 3.0        # 切入风速 m/s
WIND_RATED_SPEED = 12.0  # 额定风速 m/s
WIND_CUT_OUT = 25.0      # 切出风速 m/s
WIND_BIN_STEP = 0.5      # IEC 风格分箱步长 m/s
WIND_BIN_MAX = 25.0      # 分箱上限 m/s

# SCADA 状态码约定
STATUS_NORMAL = 0        # 正常运行
STATUS_CURTAIL = 1       # 限电/受限
STATUS_SHUTDOWN = 2      # 停机
STATUS_DERATED = 3       # 降容/欠性能

# 真实标签枚举
LABELS = ["normal", "curtailment", "shutdown", "underperform", "sensor_drift"]
LABEL_CN = {
    "normal": "正常",
    "curtailment": "限电",
    "shutdown": "停机",
    "underperform": "欠性能",
    "sensor_drift": "传感器漂移",
}
# 建议故障比例
FAULT_RATIO = {
    "normal": 0.85,
    "curtailment": 0.05,
    "shutdown": 0.03,
    "underperform": 0.05,
    "sensor_drift": 0.02,
}

# ---------------------------------------------------------------
# 光伏物理参数
# ---------------------------------------------------------------
PV_CAPACITY_KWP = 1000.0     # 装机容量 kWp
PV_INVERTER_EFF = 0.96       # 逆变器额定效率
PV_SYSTEM_LOSS = 0.02        # 系统损失
PV_TEMP_COEFF = -0.004       # 功率温度系数 /℃
PV_STC_TEMP = 25.0           # 标准测试条件温度 ℃

# ---------------------------------------------------------------
# 经济参数
# ---------------------------------------------------------------
DEFAULT_PRICE = 0.3949       # 上网电价 元/kWh（售前估算口径，可调）

# ---------------------------------------------------------------
# 异常诊断阈值（集中管理，便于调参与追溯；假设见 docs/FORMULAS.md 第 3 节）
# ---------------------------------------------------------------
# 风电
DRIFT_WS_RESID_MPS = 1.5          # 风速-转速不一致阈值(m/s)：未满发时测量风速高于转速反推风速超过此值判漂移
DRIFT_UNDERPERF_RATIO = 0.15      # 功率残差显著为负阈值(占额定比例)，低于 -0.15*P_rated 判异常
# 光伏
PV_DRIFT_YIELD_RATIO = 0.90       # 温度归一化产额比(ratio)低于此值视为产额异常(漂移)，替代原始 dc_yield 固定阈值
PV_DRIFT_DCY_RATIO = 0.88         # 旧：直流产额相对基准阈值（保留向后兼容/文档，主判据已改用 PV_DRIFT_YIELD_RATIO）
PV_DRIFT_GHI_EXCESS = 1.12        # 实测辐照超晴空期望 1.12 倍 视为辐照传感器正偏
PV_UNDER_PR_MARGIN = 0.20         # 白天 PR 低于 基准-0.20 视为欠性能（原 0.15，调至 0.20 降低误报、F1 0.920→0.942）
PV_UNDER_INV_EFF = 0.85           # 逆变器效率低于 0.85 视为欠性能
PV_DAY_POA_MIN = 100.0            # 辐照判据最小 POA 门槛(W/m2)

# 看板可用性守卫（src/ui_guard.py）
MIN_ROWS_WARN = 24                # 少于该行数提示「样本过少，结论仅供参考」
MIN_DAYS_WARN = 2                 # 时间跨度小于该天数提示「跨度不足」

# 风电分箱质量（src/wind_model.bin_quality）
WIND_BIN_MIN_COUNT = 10           # 单箱样本数达此值才算「样本充分」
AIR_DENSITY_DEFAULT = 1.225       # 标准大气密度 kg/m³（风功率密度用）

__all__ = [name for name in dir() if not name.startswith("_")]
