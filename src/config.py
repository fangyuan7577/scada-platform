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

__all__ = [name for name in dir() if not name.startswith("_")]
