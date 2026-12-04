"""派生量、判据与来源行号：唯一公式溯源表。

约定：所有物理量先在每个格元上逐格派生，再对指定区域/带内格元求平均。
本模块不提供任何“先平均再派生”的定义；一维中不存在 mean_ye 这一量。
"""
from __future__ import annotations

from .paths import ensure_repo_path

ensure_repo_path()

from flash.output_pro import hdf5pro as hp  # noqa: E402

NA = hp.NA
K2EV = 1.0 / 11604.518
E2 = hp.E2
KB = hp.KB
HBAR2_2ME = hp.HBAR2_2ME

BANDS_UM = (75.0, 125.0, 175.0, 225.0)
BAND_HALF_UM = 5.0
SIZE_WINDOW_HALF_UM = 80.0
N_BINS = 2001
LEGACY_N_BINS_DEFAULT = 4001

# 轴向字段：沿用 extract_band_regions.py:52
AXIAL_FIELD_BY_SCENE = {
    "SandwichTxN_cartesian2d": ("index", "y"),
    "SandwichTxN_cartesian2d_one": ("index", "y"),
    "SandwichTxN_cylindrical2d": ("index", "z"),
    "SandwichTxN_cylindrical2d_one": ("index", "z"),
}
# 柱坐标 yt 中横向坐标字段是 r，不是 x
TRANSVERSE_FIELD_BY_SCENE = {
    "SandwichTxN_cartesian2d": ("index", "x"),
    "SandwichTxN_cartesian2d_one": ("index", "x"),
    "SandwichTxN_cylindrical2d": ("index", "r"),
    "SandwichTxN_cylindrical2d_one": ("index", "r"),
}

RAW_FIELDS = ("dens", "ye", "sumy", "tele", "tion", "trad", "targ", "shok", "depo", "poly", "cham", "pres")
DERIVED_FIELDS = ("dens_targ", "dens_poly", "nele", "nion", "zbar", "Gamma_i", "Theta_e", "pres_Mbar", "log10_nele")
REGION_FIELDS = ("nele", "tele_eV", "dens", "dens_targ", "pres_Mbar", "log10_nele", "Gamma_i", "Theta_e")

FLASH_HDF5 = "flash/output_pro/hdf5pro/flash_hdf5.py"
CHK_IO = "flash/scenarios/private/Sandwich/TxN/SandwichTxN/analysis/InterfaceEvolution/core/chk_io.py"
CRITERIA = "flash/scenarios/private/Sandwich/TxN/SandwichTxN/analysis/InterfaceEvolution/core/criteria.py"
FIELDS = "flash/scenarios/private/Sandwich/TxN/SandwichTxN/analysis/InterfaceEvolution/core/fields.py"
SHOCK_TRACK = "flash/scenarios/private/Sandwich/TxN/SandwichTxN/analysis/InterfaceEvolution/core/shock_track.py"
VELOCITY = "flash/scenarios/private/Sandwich/TxN/SandwichTxN/analysis/InterfaceEvolution/core/velocity.py"
EXTRACT_2D = "flash/scenarios/private/Sandwich/TxN/analysis_2d/scripts/extract_band_regions.py"

FORMULA_ROWS: list[dict[str, str]] = [
    {
        "name": "dens_targ",
        "definition": "逐格 dens · targ [g/cm^3]",
        "inputs": "dens [g/cm^3], targ [1]",
        "source": f"{FLASH_HDF5}:189-194；{CHK_IO}:91",
        "note": "Si 区域判据的输入场",
    },
    {
        "name": "dens_poly",
        "definition": "逐格 dens · poly [g/cm^3]",
        "inputs": "dens [g/cm^3], poly [1]",
        "source": f"{FLASH_HDF5}:189-194",
        "note": "CH 泡沫材料密度场，与 dens_targ 同一逐格口径",
    },
    {
        "name": "nele",
        "definition": "逐格 ye · dens · NA [1/cm^3]",
        "inputs": "ye [1/g], dens [g/cm^3], NA=6.02214076e23 [1/mol]",
        "source": f"{FLASH_HDF5}:72,213-218；{CHK_IO}:82",
        "note": "NA 取 output_pro 中定义的逐摩尔常数",
    },
    {
        "name": "nion",
        "definition": "逐格 sumy · dens · NA [1/cm^3]",
        "inputs": "sumy [1/g], dens [g/cm^3], NA [1/mol]",
        "source": f"{FLASH_HDF5}:219-224；{CHK_IO}:83",
        "note": "Gamma_i 的输入",
    },
    {
        "name": "zbar",
        "definition": "逐格 ye / sumy [1]；sumy<=0 时置 0（沿用一维保护）",
        "inputs": "ye [1/g], sumy [1/g]",
        "source": f"{FLASH_HDF5}:237-242；{CHK_IO}:84",
        "note": "output_pro 的通用 eval 无除零保护，这里采用一维 chk_io 的保护",
    },
    {
        "name": "Gamma_i",
        "definition": "逐格 Zbar^2 · E2 / (a_ws · KB · tion)；a_ws=(3/(4π nion))^(1/3)",
        "inputs": "nion [1/cm^3], tion [K], zbar [1]",
        "source": f"{FLASH_HDF5}:496-520；{CHK_IO}:85",
        "note": "E2=2.30707755e-19 erg·cm；KB=1.380649e-16 erg/K",
    },
    {
        "name": "Theta_e",
        "definition": "逐格 KB · tele / E_F；E_F=HBAR2_2ME · (3π^2 nele)^(2/3)",
        "inputs": "nele [1/cm^3], tele [K]",
        "source": f"{FLASH_HDF5}:523-540；{CHK_IO}:86",
        "note": "HBAR2_2ME=6.10426431e-28 erg·cm^2",
    },
    {
        "name": "tele_eV",
        "definition": "逐格 tele [K] / 11604.518 → [eV]",
        "inputs": "tele [K]",
        "source": f"{CHK_IO}:27,93；{EXTRACT_2D}:56,68",
        "note": "FLASH 原生 tele 为 K；yt 的 code_temperature 实测等于 K",
    },
    {
        "name": "pres_Mbar",
        "definition": "逐格 pres [dyn/cm²] × 1e-12 → [Mbar]",
        "inputs": "pres [dyn/cm²]",
        "source": f"{CHK_IO}:10,60,76,94；txn_diag/raw_chk.py:derive_cells",
        "note": "FLASH 原生 pres 为 dyn/cm²；一维 chk_io 同款换算",
    },
    {
        "name": "log10_nele",
        "definition": "逐格 log10(max(nele, 1e-30)) [1]；先逐格取对数再求平均",
        "inputs": "nele [1/cm³]（逐格 ye·dens·NA）",
        "source": "txn_diag/raw_chk.py:derive_cells",
        "note": "避免 log10(mean(nele)) 与 mean(log10(nele)) 混淆",
    },
    {
        "name": "区域平均 ± 标准差",
        "definition": "先逐格派生，再在 dens_targ 半高外缘之间的轴向区间求体积加权均值与标准差；σ=sqrt(Σw(v−mean)²/Σw)",
        "inputs": "逐格派生场 + dens_targ 半高外缘 [si_l, si_r] + cell_volume 权重",
        "source": "txn_diag/bands.py:_region_stats；txn_diag/metrics.py:_si_axial_mean",
        "note": "同色细虚线仅表示 2D 带内离散度；1D 为单次仿真中心线，不画 ±σ",
    },
    {
        "name": "区域平均",
        "definition": "先逐格派生，再在 dens_targ 半高外缘之间的轴向区间内求平均：一维逐格算术平均，二维按 cell_volume 加权",
        "inputs": "逐格派生场 + dens_targ 半高外缘 [si_l, si_r] + 可选权重",
        "source": f"{CRITERIA}:58-85；txn_diag/metrics.py:_si_axial_mean；txn_diag/bands.py:_region_stats",
        "note": "targ>=0.5 只用于 si_edges 的参考水平，不再作为额外硬掩码；两种平均方式分开报告",
    },
    {
        "name": "Si half-height window（仅区域平均）",
        "definition": "ref=median(dens_targ | targ>=0.5)；半高=0.5·ref；取 dens_targ>=半高 的最外两缘（线性插值）",
        "inputs": "dens_targ, targ",
        "source": f"{CRITERIA}:58-85",
        "note": "仅用于既有区域平均窗口；不再作为边界绘制、size 定义或 σ_Si 定义",
    },
    {
        "name": "x_c",
        "definition": "nele 向上穿越 N_C 的位置（线性插值）；N_C=1.1155e21/0.351^2 cm^-3",
        "inputs": "nele, 轴向坐标",
        "source": f"{CRITERIA}:7-8,13-30",
        "note": "左右两侧分别用升序/降序剖面",
    },
    {
        "name": "x_a",
        "definition": "过密 + 60<tele_eV<600 + 距 x_c 内侧 0.5 µm 范围内，取温度梯度极值",
        "inputs": "nele, tele_eV, x_c",
        "source": f"{CRITERIA}:9-10,33-55",
        "note": "左侧 argmin(dT/dx)，右侧 argmax(dT/dx)，有效格元<3 记 NaN",
    },
    {
        "name": "冲击波（一维）",
        "definition": "shok>0.5 连续段加权质心 → 贪心轨迹 → 四条物理筛选 → 向心段速度链",
        "inputs": "shok, 轴向坐标, 时间, x_a",
        "source": f"{CRITERIA}:88-101；{SHOCK_TRACK}:24-145；{VELOCITY}:14-42",
        "note": "筛选：同号、|v_s|>|v_a|、位于 x_a 运动前方、初始距<=20 µm",
    },
    {
        "name": "σ_Si（Si 面密度，主指标）",
        "definition": "σ_Si = Σ(ρ_Si·cell_volume)/A_band×1e6；ρ_Si=dens·targ，窗口 z∈[-80,80] µm，单位 µg/cm²",
        "inputs": "dens_targ（逐格）, cell_volume, 横向带真实截面积 A_band",
        "source": "txn_diag/bands.py:band_area_cm2/sigma_si_ugcm2_with_area；txn_diag/metrics.py:_one_d_frame",
        "note": "cartesian 用单位深度条带面积，cylindrical 用环带面积；旧格心跨度口径仅保留审计对照",
    },
    {
        "name": "size = L10-90（新定义）",
        "definition": "以 w=ρ_Si×cell_volume（2D）或 ρ_Si×dx_cm（1D）为质量权重，累积质量 10% 与 90% 对应坐标之差",
        "inputs": "dens_targ（逐格）, 堆叠方向坐标, cell_volume / dx_cm",
        "source": "txn_diag/bands.py:mass_quantile_edges；txn_diag/metrics.py:_one_d_frame",
        "note": "替代旧半高外缘差；窗口为 z∈[-80,80] µm，避免边界跳变与后期质量外溢误判",
    },
]


def formula_table_text() -> str:
    lines = []
    for row in FORMULA_ROWS:
        lines.append(f"{row['name']}\n  定义: {row['definition']}\n  输入: {row['inputs']}\n  来源: {row['source']}\n  说明: {row['note']}")
    return "\n".join(lines)
