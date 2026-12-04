# -*- coding: utf-8 -*-
"""能量闭合检验配置：变量、候选公式和路径。"""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
SCEN = ANALYSIS.parents[1]
RUN_DIR = SCEN / "flash_output" / "outputfiles" / "run_hpc_1p6ns"
DATA_DIR = HERE / "data"
FIG_DIR = HERE / "figures"
STATE_CACHE = DATA_DIR / "cell_states.npz"

REQUIRED_VARS = [
    "dens", "velx", "pres", "ener", "eint", "game", "gamc",
    "pele", "pion", "prad", "tele", "tion", "trad",
    "eele", "eion", "erad", "emis", "absr", "mgdc", "cond", "fllm", "depo",
    "ye", "sumy", "lase",
] + list(["tar1", "tar2", "tar3", "tar4", "tar6"])

# PER_VOLUME / 守恒型量：dens 与压力(erg/cm3)、发射吸收率、lase、物种质量分数
# 比能(erg/g)与系数必须按平均重映射，再乘 dens 得到体能量密度。
CONSERVATIVE_VARS = [
    "dens", "pres", "pele", "pion", "prad", "emis", "absr", "lase",
] + list(["tar1", "tar2", "tar3", "tar4", "tar6"])

AVERAGE_VARS = [
    "velx", "tele", "tion", "trad", "game", "gamc", "ye", "sumy",
    "eele", "eion", "erad", "eint", "ener", "depo", "cond", "mgdc", "fllm",
]

U_CANDIDATES = ("u_game", "u_ener", "u_eint", "u_3t")
P_CANDIDATES = ("pres", "parts")
QE_CANDIDATES = ("off", "cond")
QR_CANDIDATES = ("off", "prad", "trad")
LASER_CANDIDATES = ("depo_now", "delta_rho_depo", "delta_depo")
RAD_SRC_CANDIDATES = ("off", "emis_absr", "emis_absr_times_erad")
TIME_CANDIDATES = ("left", "right", "mean")

X_RANGE_UM = (-400.0, 100.0)
NX_DEFAULT = 8192
SAMPLE_STEP_DEFAULT = 10
