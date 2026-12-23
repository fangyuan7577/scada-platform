"""可复现的合成 SCADA 数据生成器。

固定随机种子，生成风电与光伏两份逐小时数据，并注入已知故障，
用于跑通全流程与评估异常检测效果。true_label 仅用于评估，
禁止作为模型输入特征。

用法：
    python -m src.synth_data
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C


# ----------------------------------------------------------------------
# 时间轴
# ----------------------------------------------------------------------
def build_time_index(n_hours: int = C.N_HOURS, start: str = C.START_DATE) -> pd.DatetimeIndex:
    """生成逐小时时间轴。"""
    return pd.date_range(start=start, periods=n_hours, freq="h")


# ----------------------------------------------------------------------
# 风速：Weibull + 日/季节调制
# ----------------------------------------------------------------------
def generate_wind_speed(rng: np.random.Generator, ts: pd.DatetimeIndex) -> np.ndarray:
    """Weibull 基础风速，叠加季节与日内调制。"""
    k, lam = 2.0, 8.5  # Weibull 形状/尺度
    base = rng.weibull(k, size=len(ts)) * lam
    hour = ts.hour.to_numpy()
    doy = ts.day_of_year.to_numpy()
    # 日内：午后略强；季节：冬春偏大
    diurnal = 1.0 + 0.12 * np.sin(2 * np.pi * (hour - 6) / 24.0)
    seasonal = 1.0 + 0.15 * np.cos(2 * np.pi * (doy - 15) / 365.0)
    speed = base * diurnal * seasonal
    return np.clip(speed, 0.0, 30.0)


def wind_power_curve(speed: np.ndarray) -> np.ndarray:
    """简化风机功率曲线（切入-额定-切出），输出 kW。"""
    speed = np.asarray(speed, dtype=float)
    power = np.zeros_like(speed)
    # 切入至额定：三次曲线段，保证平滑且端点连续
    mask_ramp = (speed >= C.WIND_CUT_IN) & (speed < C.WIND_RATED_SPEED)
    x = (speed[mask_ramp] - C.WIND_CUT_IN) / (C.WIND_RATED_SPEED - C.WIND_CUT_IN)
    power[mask_ramp] = C.WIND_RATED_KW * (x ** 3)
    # 额定段
    mask_rated = (speed >= C.WIND_RATED_SPEED) & (speed < C.WIND_CUT_OUT)
    power[mask_rated] = C.WIND_RATED_KW
    # 切出以上为 0
    return power


# ----------------------------------------------------------------------
# 故障注入（风电）
# ----------------------------------------------------------------------
def _pick_label_mask(rng: np.random.Generator, n: int) -> np.ndarray:
    """按建议比例随机分配标签。"""
    labels = np.full(n, "normal", dtype=object)
    idx = rng.permutation(n)
    pos = 0
    for name in ["curtailment", "shutdown", "underperform", "sensor_drift"]:
        cnt = int(round(C.FAULT_RATIO[name] * n))
        labels[idx[pos:pos + cnt]] = name
        pos += cnt
    return labels


def generate_wind_dataframe(seed: int = C.RANDOM_SEED, n_hours: int = C.N_HOURS) -> pd.DataFrame:
    """生成单台风机逐小时数据（含故障注入）。"""
    rng = np.random.default_rng(seed)
    ts = build_time_index(n_hours)

    true_speed = generate_wind_speed(rng, ts)
    power = wind_power_curve(true_speed)
    # 量测噪声（并受额定容量物理约束）
    power = np.clip(power * (1.0 + rng.normal(0, 0.04, n_hours)), 0, C.WIND_RATED_KW)

    pitch = np.where(true_speed < C.WIND_RATED_SPEED, 0.0, (true_speed - C.WIND_RATED_SPEED) * 1.5)
    rotor_rpm = np.where(power > 0, np.clip(6.0 + 9.0 * power / C.WIND_RATED_KW, 0, 18), 0.0)
    ambient = 12.0 + 12.0 * np.sin(2 * np.pi * (ts.day_of_year.to_numpy() - 100) / 365.0) + rng.normal(0, 2, n_hours)

    labels = _pick_label_mask(rng, n_hours)
    status = np.full(n_hours, C.STATUS_NORMAL, dtype=int)
    wind_meas = true_speed.copy()
    temp_meas = ambient.copy()

    for i in range(n_hours):
        lab = labels[i]
        if lab == "curtailment":
            cap = C.WIND_RATED_KW * rng.uniform(0.25, 0.55)
            power[i] = min(power[i], cap)
            status[i] = C.STATUS_CURTAIL
        elif lab == "shutdown":
            power[i] = 0.0
            status[i] = C.STATUS_SHUTDOWN
            rotor_rpm[i] = 0.0
        elif lab == "underperform":
            power[i] = power[i] * rng.uniform(0.45, 0.65)
            status[i] = C.STATUS_DERATED
        elif lab == "sensor_drift":
            # 风速传感器正偏，导致按测量值看功率偏低；温度也漂移
            wind_meas[i] = max(0.0, true_speed[i] + rng.uniform(2.5, 4.0))
            temp_meas[i] = ambient[i] + rng.uniform(3.0, 6.0)

    df = pd.DataFrame({
        "timestamp": ts,
        "turbine_id": "WTG-01",
        "wind_speed": np.round(wind_meas, 3),
        "power_kw": np.round(power, 3),
        "pitch_deg": np.round(pitch, 3),
        "rotor_rpm": np.round(rotor_rpm, 3),
        "ambient_temp": np.round(temp_meas, 3),
        "status": status,
        "true_label": labels,
    })
    return df


# ----------------------------------------------------------------------
# 光伏：GHI/POA + 简化效率模型
# ----------------------------------------------------------------------
def generate_pv_dataframe(seed: int = C.RANDOM_SEED + 1, n_hours: int = C.N_HOURS) -> pd.DataFrame:
    """生成光伏电站逐小时数据（含故障注入）。"""
    rng = np.random.default_rng(seed)
    ts = build_time_index(n_hours)
    hour = ts.hour.to_numpy()
    doy = ts.day_of_year.to_numpy()

    # 太阳高度角近似（正弦，夜间为 0）
    solar_alt = np.sin(np.pi * (hour - 6) / 12.0)
    solar_alt = np.clip(solar_alt, 0.0, None)
    # 季节修正：夏季更强
    season = 0.75 + 0.35 * np.sin(2 * np.pi * (doy - 80) / 365.0)
    clear_sky = 1000.0 * solar_alt * season
    # 云量随机削减
    cloud = rng.uniform(0.55, 1.0, n_hours)
    ghi = np.clip(clear_sky * cloud, 0, None)
    # POA 与 GHI 相关，倾角增益
    poa = np.clip(ghi * rng.uniform(1.05, 1.2, n_hours), 0, None)

    module_temp = 20.0 + 0.028 * poa + 8.0 * np.sin(2 * np.pi * (doy - 100) / 365.0) + rng.normal(0, 1.5, n_hours)
    module_temp = np.where(ghi > 0, module_temp, 10.0)

    # 理论直流功率：辐照 × 装机 × 温度修正
    temp_derate = 1.0 + C.PV_TEMP_COEFF * (module_temp - C.PV_STC_TEMP)
    dc_theory = C.PV_CAPACITY_KWP * (poa / 1000.0) * np.clip(temp_derate, 0.5, 1.1)
    dc_power = np.clip(dc_theory * (1.0 + rng.normal(0, 0.03, n_hours)), 0, None)
    ac_power = dc_power * C.PV_INVERTER_EFF * (1.0 - C.PV_SYSTEM_LOSS)
    ac_power = np.where(ghi > 0, ac_power, 0.0)

    labels = _pick_label_mask(rng, n_hours)
    inverter_status = np.zeros(n_hours, dtype=int)  # 0 正常
    ghi_meas = ghi.copy()
    temp_meas = module_temp.copy()

    for i in range(n_hours):
        lab = labels[i]
        if lab == "curtailment":
            cap = C.PV_CAPACITY_KWP * C.PV_INVERTER_EFF * rng.uniform(0.3, 0.6)
            ac_power[i] = min(ac_power[i], cap)
            inverter_status[i] = C.STATUS_CURTAIL
        elif lab == "shutdown":
            ac_power[i] = 0.0
            dc_power[i] = 0.0
            inverter_status[i] = C.STATUS_SHUTDOWN
        elif lab == "underperform":
            ac_power[i] = ac_power[i] * rng.uniform(0.5, 0.7)
            inverter_status[i] = C.STATUS_DERATED
        elif lab == "sensor_drift":
            # 辐照传感器正偏 → 理论偏高、PR 偏低
            ghi_meas[i] = ghi[i] * rng.uniform(1.15, 1.35)
            poa[i] = poa[i] * rng.uniform(1.15, 1.35)
            temp_meas[i] = module_temp[i] + rng.uniform(4.0, 8.0)

    df = pd.DataFrame({
        "timestamp": ts,
        "plant_id": "PV-01",
        "ghi": np.round(ghi_meas, 3),
        "poa": np.round(poa, 3),
        "module_temp": np.round(temp_meas, 3),
        "dc_power_kw": np.round(dc_power, 3),
        "ac_power_kw": np.round(ac_power, 3),
        "inverter_status": inverter_status,
        "true_label": labels,
    })
    return df


# ----------------------------------------------------------------------
# 入口
# ----------------------------------------------------------------------
def generate_all(seed: int = C.RANDOM_SEED, n_hours: int = C.N_HOURS,
                 out_dir=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """生成并保存两份 CSV。"""
    from pathlib import Path
    out = Path(out_dir) if out_dir else C.DATA_DIR
    out.mkdir(parents=True, exist_ok=True)

    wind = generate_wind_dataframe(seed=seed, n_hours=n_hours)
    pv = generate_pv_dataframe(seed=seed + 1, n_hours=n_hours)
    wind.to_csv(out / "sample_wind.csv", index=False, encoding="utf-8")
    pv.to_csv(out / "sample_pv.csv", index=False, encoding="utf-8")
    return wind, pv


def main() -> None:
    wind, pv = generate_all()
    print(f"[synth] 风电 {len(wind)} 行 -> {C.WIND_CSV}")
    print(f"[synth] 光伏 {len(pv)} 行 -> {C.PV_CSV}")
    print("[synth] 风电标签分布：")
    print(wind["true_label"].value_counts().to_string())
    print("[synth] 光伏标签分布：")
    print(pv["true_label"].value_counts().to_string())


if __name__ == "__main__":
    main()
