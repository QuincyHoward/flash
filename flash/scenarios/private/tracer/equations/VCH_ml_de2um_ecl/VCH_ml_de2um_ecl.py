"""
VCH_ml_de2um 场景 — 1D 多薄层示踪靶 (CH 基体 + V 屏蔽层) 密度变体
═══════════════════════════════════════════════════════════════════

由 VCH_ml 派生，与基准的唯一物理差异: 2 um 处 CH 示踪薄层 tar2
(x = 2.0-2.1 um) 的密度由 1.0 改为 4.54 g/cm^3（取常温常压 Ti 密度值，
但材料仍为 CH，不改 A/Z/EOS/op 表），用于单独研究密度效应。

  * 1D 笛卡尔域 x=[-0.04, 0.01] cm，FLASH_3T，NXB=16，MAXBLOCKS=4096
  * 单光束 0.351um 激光（透镜 x=-1.0，靶 x=0），82 点功率脉冲
  * 8 物种 12 区分层（delta=0.1um, L1=1um, L2=2um, L3=3um, L4=4um,
    L6=6um, D=50um; 示踪层间距均为 samp）:

      x < 0                        cham [氦 He, 1e-6 g/cm^3]
      0        < x < delta         shld [钒 V,  6.11 g/cm^3]
      delta    < x < L1            samp [碳氢 CH, 1.0 g/cm^3]
      L1       < x < L1+delta      tar1 [碳氢 CH, 1.0 g/cm^3]  ← 示踪薄层 1
      L1+delta < x < L2            samp [碳氢 CH]
      L2       < x < L2+delta      tar2 [碳氢 CH, 4.54 g/cm^3] ← 示踪薄层 2 (本变体)
      L2+delta < x < L3            samp [碳氢 CH]
      L3       < x < L3+delta      tar3 [碳氢 CH, 1.0 g/cm^3]  ← 示踪薄层 3
      L3+delta < x < L4            samp [碳氢 CH]
      L4       < x < L4+delta      tar4 [碳氢 CH, 1.0 g/cm^3]  ← 示踪薄层 4
      L4+delta < x < L6            samp [碳氢 CH]
      L6       < x < L6+delta      tar6 [碳氢 CH, 1.0 g/cm^3]  ← 示踪薄层 6
      L6+delta < x < L6+delta+D    samp [碳氢 CH]
      其余 (x<-0.04 域外 / x>56.1um)  cham [氦 He]

  * 8 物种标记: cham/shld/samp/tar1/tar2/tar3/tar4/tar6。tar1/tar2/tar3/tar4/tar6
    物质同为 CH 但用独立物种标记以便诊断追踪；仅 tar2 密度为 4.54 g/cm^3。
  * MGD 10 能群辐射，tabular EOS/opacity (ionmix4)

用法:
  cd <flash 包目录>
  python -m flash.scenarios.private.tracer.VCH_ml_de2um.VCH_ml_de2um
"""

import sys
import os
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List

# 统一 stdout/stderr 为 UTF-8，避免 GBK 控制台报错
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


# ── Bootstrap: 定位 flash 包根目录 ─────────────────────────
_ROOT = Path(__file__).resolve().parent
for _ in range(14):
    if (_ROOT / "pyproject.toml").exists():
        break
    _ROOT = _ROOT.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _get_sim_user_dir() -> str:
    from flash.scenarios.core.runner import get_sim_user_dir as _sud
    return _sud()


SIM_USER_DIR = _get_sim_user_dir()

# 运行模式: "wsl" 本机 WSL 运行; "hpc" 超算(经 flash_run HpcRunner 分阶段驱动)
# 一键切换即修改此行; 也可用环境变量 FLASH_RUN_MODE 覆盖
RUN_MODE = "wsl"

# ── 可配置参数 ────────────────────────────────────────────
config_constants = {
    # 分层几何 (μm): delta=屏蔽层/示踪层厚度, L1/L2/L3/L4/L6=示踪层外边界
    # (累积位置, cm 值见 sim_tarXRadius), D=尾部 samp 厚度
    "delta_um": 0.1,
    "L1_um": 1.0,
    "L2_um": 2.0,
    "L3_um": 3.0,
    "L4_um": 4.0,
    "L6_um": 6.0,
    "D_um": 50.0,
    # 仿真结束时间 (s)。搭建验证阶段设为极小值; 正式物理运行时恢复 1.6e-9。
    "tmax": 4.0e-10,  # eflux 物理量核对：0.40 ns 足够
    # 仿真域 (cm)
    "xmin": -0.04,
    "xmax": 0.01,
    # 网格
    "nblockx": 8,
    "lrefine_max": 9,
    # 输出: 只保存 chk，每 10 ps 一帧；plt 全部禁用。
    # FLASH 的 *IntervalTime 与 *IntervalStep 是 OR 双触发，必须同时关闭 Step 通道。
    "checkpoint_interval_s": 1.0e-11,
    # 采用 VTi_cartesian2d_one 已验证的 chk-only 组合：
    # IntervalStep 用极大值禁用步数通道，plotFileIntervalTime=0 禁用时间通道。
    "output_interval_steps_disabled": 2000000000,  # INTEGER par，不能用 2e9 科学计数法
    "plot_interval_time": 0.0,
    # 维度 (用于按装置×维度自动配置资源核数)
    "dimension": 1,
    # MPI 进程数: None → 按装置×维度自动计算; 显式指定则覆盖
    "nprocs": None,
    # 超算 SLURM 分区/ntasks: sinfo 实测 v5_192 每节点 48 CPUs，按整节点计费，
    # 因此必须 --ntasks=48 满核。切勿用 1D 默认值 7（同样计费但只利用 7/48 核）。
    "slurm_partition": "v5_192",
    "slurm_ntasks": 48,
}

# FLASH setup 标志 (wsl/hpc 共用) — 8 物种
SETUP_FLAGS = (
    "-1d +cartesian -nxb=16 +hdf5typeio species=cham,shld,samp,tar1,tar2,tar3,tar4,tar6 "
    "+mtmmmt +laser +uhd3t +mgd mgd_meshgroups=10 "
    "ed_maxPulseSections=300 -maxblocks=4096"
)

# 仿真/对象/par 命名 (与 VCH_ml 区分, 避免相互覆盖 objdir)
SIM_NAME = "LaserSlab_VCHml_de2um_ecl"
PAR_FILENAME = "laserslab_vchml_de2um_ecl.par"

# 规范物理参数（沿用水脉冲/MGD 等内嵌字典, 自包含）
from flash.input_gen.gen_par.defaults import (  # noqa: E402
    LAYER_TRACER_BASELINE,
    pulse_from_params,
)

# 场景目录
SCRIPT_DIR = Path(__file__).resolve().parent
INPUT_DIR = SCRIPT_DIR / "flash_input"
OUTPUT_DIR = SCRIPT_DIR / "flash_output"
PLOTS_DIR = OUTPUT_DIR / "plots"

# 物种列表 (绘图/生成器共用, 顺序即 FLASH 物种常量顺序)
SPECIES_LIST = ["cham", "shld", "samp", "tar1", "tar2", "tar3", "tar4", "tar6"]


def log(msg: str, level: str = "INFO"):
    tag = {"INFO": "[i]", "OK": "[OK]", "WARN": "[!]", "ERROR": "[X]", "STEP": "[-]"}.get(level, "[i]")
    print(f"  {tag} {msg}")


# ── 物种定义 (CH 多薄层场景) ───────────────────────────────
def build_species_defs(delta_cm: float, L1: float, L2: float, L3: float,
                       L4: float, L6: float, D: float) -> List[dict]:
    """构建 8 物种定义：cham=He, shld=V, samp/tar1/tar2/tar3/tar4/tar6=CH (同一张表)。

    固体层初始均为常温 (290.11375 K) 固体密度 (V 6.11, CH 1.0)，
    唯一例外为本变体的 tar2: CH 材料、rho=4.54 g/cm^3。
    几何经 radius/height (+ radius_param/height_param) 声明为 FLASH
    运行时参数 (Config 默认值 + Simulation_data 声明 + Simulation_init
    读取), Simulation_initBlock 的区域边界引用这些参数表达式 —
    **只改 .par 中的参数值即可改变场景几何, 无需改代码**:

        sim_shldRadius = delta   (屏蔽层/示踪薄层厚度)
        sim_tar1Radius = L1      (tar1 层外边界累积位置)
        sim_tar2Radius = L2
        sim_tar3Radius = L3
        sim_tar4Radius = L4
        sim_tar6Radius = L6
        sim_sampHeight = D       (尾部 samp 厚度)
    """
    he_file = "He-BADGER-TOPS-Final.cn4"
    v_file = "V-BADGER-TOPS.cn4"
    ch_file = "CH-QC-1-001.cn4"
    return [
        # 腔室: 稀氦 (区域外默认物种)
        {"name": "cham", "file": he_file, "rho": 1.0e-6, "A": 4.002602, "Z": 2.0},
        # 屏蔽层: 钒 V (厚度 = delta, 固体密度)
        {"name": "shld", "file": v_file, "rho": 6.11, "A": 50.9415, "Z": 23,
         "radius": delta_cm},
        # 基体层: CH (samp 多次出现; height = 尾部 samp 厚度 D)
        {"name": "samp", "file": ch_file, "rho": 1.0, "A": 6.509, "Z": 3.5,
         "height": D},
        # 示踪薄层 1-4, 6: CH 标记 (radius = 累积外边界 L1/L2/L3/L4/L6)
        {"name": "tar1", "file": ch_file, "rho": 1.0, "A": 6.509, "Z": 3.5,
         "radius": L1, "radius_param": "sim_tar1Radius"},
        # 唯一密度差异: 2um 处 CH 示踪层 rho 1.0 → 4.54 g/cm^3 (材料仍 CH)
        {"name": "tar2", "file": ch_file, "rho": 4.54, "A": 6.509, "Z": 3.5,
         "radius": L2, "radius_param": "sim_tar2Radius"},
        {"name": "tar3", "file": ch_file, "rho": 1.0, "A": 6.509, "Z": 3.5,
         "radius": L3, "radius_param": "sim_tar3Radius"},
        {"name": "tar4", "file": ch_file, "rho": 1.0, "A": 6.509, "Z": 3.5,
         "radius": L4, "radius_param": "sim_tar4Radius"},
        {"name": "tar6", "file": ch_file, "rho": 1.0, "A": 6.509, "Z": 3.5,
         "radius": L6, "radius_param": "sim_tar6Radius"},
    ]


# ── 步骤 1: 生成 FLASH 输入文件 ───────────────────────────
def generate_input_files(cfg: Dict[str, Any]) -> Dict[str, str]:
    from flash.input_gen.gen_par import ParGeneratorExtended
    from flash.input_gen.gen_config import ConfigGenerator
    from flash.input_gen.gen_makefile import MakefileGenerator
    from flash.input_gen.gen_sim_data import SimDataGenerator
    from flash.input_gen.gen_sim_init import SimInitGenerator
    from flash.input_gen.gen_sim_initblock import BlockGenerator, GridBuilder
    from flash.input_gen.gen_shell_script import ShellScriptGenerator

    delta_cm = cfg["delta_um"] * 1e-4
    L1 = cfg["L1_um"] * 1e-4
    L2 = cfg["L2_um"] * 1e-4
    L3 = cfg["L3_um"] * 1e-4
    L4 = cfg["L4_um"] * 1e-4
    L6 = cfg["L6_um"] * 1e-4
    D = cfg["D_um"] * 1e-4

    species_defs = build_species_defs(delta_cm, L1, L2, L3, L4, L6, D)
    sim_path = f"{SIM_USER_DIR}/{SIM_NAME}"
    objdir = f"{SIM_USER_DIR}/{SIM_NAME}"
    par_filename = PAR_FILENAME

    from flash.scenarios.core.runner import default_nprocs
    # 维度感知资源默认值: 未显式指定时按装置×维度自动计算
    nprocs = cfg["nprocs"] or default_nprocs(cfg["dimension"], is_hpc=False)
    slurm_ntasks = cfg["slurm_ntasks"] or default_nprocs(cfg["dimension"], is_hpc=True)

    result: Dict[str, str] = {}
    INPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. par（内嵌规范参数 CH_FLASH_PAR + 物种/几何覆写）──
    log("  [1/9] 生成 .par 文件...", "STEP")
    # ★ 2026-10-21: 用"载入族物理基线 + 声明物性"取代历史的
    #   `dict(CH_FLASH_PAR)` + `_params.clear()` + 逐键重灌。
    #   基线 (LAYER_TRACER_BASELINE) 由 6 份同机制 par 逐键比对得到, 只含
    #   族内不变、与材料无关的设置, **不含** ms_*/sim_rho*/eos_*表/op_*表。
    par_gen = ParGeneratorExtended(simulation_name=SIM_NAME, dimension=1)
    par_gen.reset_to(LAYER_TRACER_BASELINE)
    # 覆写: 几何与材料 (shld 从零宽 CH 占位 → 0.1um V 实体层)
    # 分层几何全部经运行时参数控制 (Simulation_initBlock 引用这些参数),
    # 只改 .par 中以下 7 个值即可改变场景几何, 无需改代码:
    #   [0, shldR] shld | [shldR, tar1R] samp | [tar1R, tar1R+shldR] tar1 |
    #   [tar1R+shldR, tar2R] samp | [tar2R, tar2R+shldR] tar2 |
    #   [tar2R+shldR, tar3R] samp | [tar3R, tar3R+shldR] tar3 |
    #   [tar3R+shldR, tar4R] samp | [tar4R, tar4R+shldR] tar4 |
    #   [tar4R+shldR, tar6R] samp | [tar6R, tar6R+shldR] tar6 |
    #   [tar6R+shldR, tar6R+shldR+sampH] samp | 其余 cham
    par_gen.set("sim_shldRadius", delta_cm)             # delta (示踪层/屏蔽层厚度)
    par_gen.set("sim_tar1Radius", L1)                   # L1
    par_gen.set("sim_tar2Radius", L2)                   # L2
    par_gen.set("sim_tar3Radius", L3)                   # L3
    par_gen.set("sim_tar4Radius", L4)                   # L4 = 4.0e-4 cm
    par_gen.set("sim_tar6Radius", L6)                   # L6 = 6.0e-4 cm
    par_gen.set("sim_sampHeight", D)                    # D
    # ── 物性五元组（sim_rho/ms_A/ms_Z/eos/op）: 唯一真源 = 本场景 species_defs ──
    # ★★★ 2026-10-21 机制修复: 历史做法用 SHLD_MATERIAL 分支 / 模板占位值
    #   (tracer/_par_layers.CH_FLASH_PAR) 决定物性, 其 ms_*/sim_rho*/eos_*表/
    #   op_*表 会作为 par 显式值覆盖 Config 里由 species_defs 注册的正确默认值
    #   (V/Ti 屏蔽层曾按 CH 的 A/Z 计算 ⇒ t=0 压强高估 15.1 倍)。
    #   现在一律由 species_defs 逐物种显式声明, 并强制校验 (不一致即 raise)。
    par_gen.set_species_materials(species_defs)
    par_gen.assert_material_binding(species_defs)
    assert abs(float(par_gen.get("ms_shldA")) - 50.9415) < 1e-9, "ms_shldA 覆写失败"
    assert abs(float(par_gen.get("ms_shldZ")) - 23.0) < 1e-9, "ms_shldZ 覆写失败"
    # 新增: tar1-tar4/tar6 表绑定 (CH, 与 samp 同表)
    for tar in ("tar1", "tar2", "tar3", "tar4", "tar6"):
        par_gen.set(f"eos_{tar}EosType", "eos_tab")
        par_gen.set(f"eos_{tar}SubType", "ionmix4")
        par_gen.set(f"eos_{tar}TableFile", "CH-QC-1-001.cn4")
        par_gen.set(f"op_{tar}Absorb", "op_tabpa")
        par_gen.set(f"op_{tar}Emiss", "op_tabpe")
        par_gen.set(f"op_{tar}Trans", "op_tabro")
        par_gen.set(f"op_{tar}FileType", "ionmix4")
        par_gen.set(f"op_{tar}FileName", "CH-QC-1-001.cn4")
    # 覆写: 运行控制 + 输出（OR 双触发必须同时处理）
    par_gen.set("tmax", cfg["tmax"])
    par_gen.set("checkpointFileIntervalTime", cfg["checkpoint_interval_s"])
    par_gen.set("checkpointFileIntervalStep", cfg["output_interval_steps_disabled"])
    par_gen.set("plotFileIntervalTime", cfg["plot_interval_time"])
    par_gen.set("plotFileIntervalStep", cfg["output_interval_steps_disabled"])
    par_gen.set("ignoreForcedPlot", True)  # bool → par 中的 .true.（不能用字符串，否则被加引号）
    # 逐 cell 闭合验证要求 cell 身份在相邻 chk 间不变：锁定 AMR 结构。
    par_gen.set("lrefine_max", 9)
    par_gen.set("lrefine_min", 9)
    par_gen.set("lrefine_min_init", 9)
    par_gen.set("nrefs", 2000000000)  # INTEGER par，禁止后续 refine/derefine
    # eflux 短测脉冲：把 82 段功率整体提高 3 倍，保证 0.40 ns 内有充分沉积
    for _k in range(1, 83):
        _key = f"ed_power_1_{_k}"
        try:
            _v = float(par_gen.get(_key))
            if _v > 0:
                par_gen.set(_key, _v * 3.0)
        except Exception:
            pass
    # 覆写: plotfile 输出变量白名单 (模板为 4 物种旧列表且含已删除的 targ;
    # FLASH 只输出 plot_var_N 白名单内的变量, 必须与 6 物种对齐)
    _PLOT_VARS = ["dens", "depo", "tele", "tion", "trad", "ye", "sumy",
                  "cham", "shld", "samp", "tar1", "tar2", "tar3", "tar4",
                  "tar6", "fllm"]
    for i, v in enumerate(_PLOT_VARS, start=1):
        par_gen.set(f"plot_var_{i}", f"{v:<4s}")
    par_path = par_gen.save(str(INPUT_DIR / par_filename))
    result["par"] = str(par_path)
    log(f"    .par → {par_path.name} ✓")

    # ── 2. Config（8 物种注册, eos/op PARAMETER 自动生成）──
    log("  [2/9] 生成 Config (8 species)...", "STEP")
    config_path = ConfigGenerator().save(
        str(INPUT_DIR / "Config"), simulation_path=sim_path, species_defs=species_defs,
    )
    # Append 4-character eflux variables AFTER generator so regeneration is safe.
    _ecl_vars = (
        "eu0", "cto", "cot", "chy", "cra", "cdf", "cso",
        "cla", "chx", "cox", "ceu", "cii", "crr",
        "fxm", "fxe", "fxr",
        # r001..r010 are produced automatically by MGD and must NOT be declared
        # again in Config (duplicate HDF5 dataset name).
        *[f"q{i:02d}" for i in range(1, 11)],
        *[f"s{i:02d}" for i in range(1, 11)],
    )
    with config_path.open("a", encoding="utf-8") as _fh:
        for _v in _ecl_vars:
            _fh.write(f"\nD ecl diagnostic {_v}\nVARIABLE {_v} TYPE: PER_VOLUME\n")
    result["config"] = str(config_path)
    log(f"    Config → Config (+{len(_ecl_vars)} ecl variables) ✓")

    # ── 3. Makefile (Simulation 片段) ─────────────────────
    log("  [3/9] 生成 Makefile...", "STEP")
    MakefileGenerator().save(str(INPUT_DIR / "Makefile"), sim_path=sim_path)
    # eflux diagnostics are inlined in Simulation_adjustEvolution.F90;
    # no custom Makefile object (ifort setup cannot build arbitrary Simulation_*.o).
    result["makefile"] = str(INPUT_DIR / "Makefile")

    # ── 4. Simulation_data.F90 ────────────────────────────
    log("  [4/9] 生成 Simulation_data.F90...", "STEP")
    SimDataGenerator().save(str(INPUT_DIR / "Simulation_data.F90"), species=species_defs)
    result["sim_data"] = str(INPUT_DIR / "Simulation_data.F90")

    # ── 5. Simulation_init.F90 ────────────────────────────
    log("  [5/9] 生成 Simulation_init.F90...", "STEP")
    SimInitGenerator().save(str(INPUT_DIR / "Simulation_init.F90"), params={"species": species_defs})
    result["sim_init"] = str(INPUT_DIR / "Simulation_init.F90")

    # ── 6. Simulation_initBlock.F90（8 物种 12 区分层）──────
    log("  [6/9] 生成 Simulation_initBlock.F90 (8 species, 12 regions)...", "STEP")
    builder = GridBuilder(dim=1, geometry="cartesian", domain=(cfg["xmin"], cfg["xmax"]))
    for sp in species_defs:
        builder.set_material(sp["name"], rho=sp["rho"], tele=290.11375,
                             tion=290.11375, trad=290.11375)
    # 分层边界: 数值 x_range 供采样/预诊断; x_expr (参数表达式) 供
    # Simulation_initBlock 代码生成 — 几何由 .par 运行时参数控制。
    # 未命中区域 → cham 兜底 (x<0 与 x>L3+delta+D)。
    builder.add_region(
        "shld", species="shld", x_range=(0.0, delta_cm),
        x_expr=("0.0", "sim_shldRadius"))
    builder.add_region(
        "samp_1", species="samp", x_range=(delta_cm, L1),
        x_expr=("sim_shldRadius", "sim_tar1Radius"))
    builder.add_region(
        "tar1", species="tar1", x_range=(L1, L1 + delta_cm),
        x_expr=("sim_tar1Radius", "sim_tar1Radius + sim_shldRadius"))
    builder.add_region(
        "samp_2", species="samp", x_range=(L1 + delta_cm, L2),
        x_expr=("sim_tar1Radius + sim_shldRadius", "sim_tar2Radius"))
    builder.add_region(
        "tar2", species="tar2", x_range=(L2, L2 + delta_cm),
        x_expr=("sim_tar2Radius", "sim_tar2Radius + sim_shldRadius"))
    builder.add_region(
        "samp_3", species="samp", x_range=(L2 + delta_cm, L3),
        x_expr=("sim_tar2Radius + sim_shldRadius", "sim_tar3Radius"))
    builder.add_region(
        "tar3", species="tar3", x_range=(L3, L3 + delta_cm),
        x_expr=("sim_tar3Radius", "sim_tar3Radius + sim_shldRadius"))
    builder.add_region(
        "samp_4", species="samp", x_range=(L3 + delta_cm, L4),
        x_expr=("sim_tar3Radius + sim_shldRadius", "sim_tar4Radius"))
    builder.add_region(
        "tar4", species="tar4", x_range=(L4, L4 + delta_cm),
        x_expr=("sim_tar4Radius", "sim_tar4Radius + sim_shldRadius"))
    builder.add_region(
        "samp_5", species="samp", x_range=(L4 + delta_cm, L6),
        x_expr=("sim_tar4Radius + sim_shldRadius", "sim_tar6Radius"))
    builder.add_region(
        "tar6", species="tar6", x_range=(L6, L6 + delta_cm),
        x_expr=("sim_tar6Radius", "sim_tar6Radius + sim_shldRadius"))
    builder.add_region(
        "samp_rear", species="samp",
        x_range=(L6 + delta_cm, L6 + delta_cm + D),
        x_expr=("sim_tar6Radius + sim_shldRadius",
                "sim_tar6Radius + sim_shldRadius + sim_sampHeight"))
    block_gen = BlockGenerator(
        simulation_name=SIM_NAME, sim_path=sim_path, species=SPECIES_LIST,
    )
    block_gen.build(builder)
    block_path = block_gen.save(str(INPUT_DIR / "Simulation_initBlock.F90"))
    result["sim_initblock"] = str(block_path)
    log(f"    Simulation_initBlock.F90 ({len(builder.regions)} regions) ✓")

    # ── 7. EOS/opacity .cn4（多级查找复制到 flash_input）──
    log("  [7/9] 复制 EOS/opacity 表...", "STEP")

    def _copy_cn4(filename: str, aliases) -> bool:
        """按 注册表别名 → eos_op_data 递归 → 旧仓库兜底 的顺序复制 .cn4。

        注意: copy_eos_file 源缺失时返回 None 而非抛异常, 必须显式校验。
        """
        from flash.input_gen.gen_eos_op import EOSOpacityGenerator
        # 1) 注册表别名路径 (注册表与数据布局一致时直接命中)
        dst = EOSOpacityGenerator().copy_eos_file(aliases[0], INPUT_DIR)
        if dst is not None and Path(dst).exists():
            return True
        # 2) eos_op_data 递归按文件名查找 (容忍平铺/子目录布局差异)
        data_root = _ROOT / "flash" / "input_gen" / "gen_eos_op" / "eos_op_data"
        for cand in data_root.rglob(filename):
            shutil.copyfile(cand, INPUT_DIR / filename)
            log(f"    {filename} ← {cand.relative_to(data_root)}", "INFO")
            return True
        # 3) 旧仓库兜底 (flash_c; 新克隆仓库表尚未补齐时的过渡方案)
        legacy = _ROOT.parent / "flash_c" / "flash" / "input_gen" / "gen_eos_op" / "eos_op_data"
        if legacy.is_dir():
            for cand in legacy.rglob(filename):
                shutil.copyfile(cand, INPUT_DIR / filename)
                log(f"    {filename} ← 旧仓库兜底: {cand.relative_to(legacy)}", "WARN")
                return True
        log(f"    {filename} 缺失 (注册表/数据目录/旧仓库均未找到)", "ERROR")
        return False

    ok_all = True
    for filename, aliases in (
        ("He-BADGER-TOPS-Final.cn4", ("he_badger",)),
        ("V-BADGER-TOPS.cn4", ("v_badger",)),
        ("CH-QC-1-001.cn4", ("ch_qc",)),
    ):
        if not _copy_cn4(filename, aliases):
            ok_all = False
    if not ok_all:
        log("EOS/opacity 表不齐全, 终止 (FLASH 将因缺表 abort)", "ERROR")
        return result

    # ── 8. run_flash.sh (wsl) + submit_flash.sh (hpc) ────
    log("  [8/9] 生成运行脚本 (wsl + hpc)...", "STEP")
    setup_cmd = ShellScriptGenerator.build_setup_cmd(
        sim_path=sim_path, objdir=objdir, parfile=par_filename, flags=SETUP_FLAGS,
    )
    # FLASH 输出收集目录: {场景}/flash_output/outputfiles — 生成脚本与
    # runner.WslSpec.outputfiles_dir 两端必须一致
    from flash.scenarios.core.runner import _to_wsl_path
    collect_dir_wsl = _to_wsl_path(OUTPUT_DIR / "outputfiles")
    wsl_config = {
        "sim_user_dir": SIM_USER_DIR, "dimension": cfg["dimension"],
        "platform": "local", "setup_cmd": setup_cmd,
        "nprocs": nprocs, "sim_path": sim_path, "object_dir": objdir,
        "flash_home": f"$HOME/{SIM_USER_DIR}/FLASH/FLASH4.8",
        "collect_dir": collect_dir_wsl,
    }
    ShellScriptGenerator(config=wsl_config).save(
        str(INPUT_DIR / "run_flash.sh"), "wsl", par_file=par_filename,
    )
    result["script_wsl"] = str(INPUT_DIR / "run_flash.sh")
    log(f"    run_flash.sh ✓")
    hpc_config = {
        "sim_user_dir": SIM_USER_DIR, "dimension": cfg["dimension"],
        "platform": "hpc", "setup_cmd": setup_cmd,
        "nprocs": slurm_ntasks,
        "sim_path": sim_path, "object_dir": objdir,
        "par_file": par_filename, "flash_home": f"$HOME/{SIM_USER_DIR}/FLASH/FLASH4.8",
        "flash_exe": "flash4", "build_cores": 32,
        "slurm_partition": cfg.get("slurm_partition", "v5_192"),
        "slurm_nodes": 1, "slurm_ntasks": slurm_ntasks,
        "slurm_job_name": "VCH_ml_de2um_ecl", "slurm_walltime": "24:00:00",
        "slurm_modules": ["mpich/3.2-gcc9.3", "hdf5/1.8.18"],
        # srun 直启 oneAPI MPI 在本集群 PMI2 握手失败, 用 mpiexec 实测正常
        "slurm_mpi_runner": "mpiexec",
        # 模块加载后补 source oneAPI setvars: Makefile.h 硬编码 oneAPI mpiifort,
        # 作业中 module purge 会清掉其环境变量导致链接找不到 -lmpifort/-lmpi
        "slurm_env_lines": [
            "source /public1/soft/oneAPI/2022.1/setvars.sh >/dev/null 2>&1 || true",
        ],
    }
    ShellScriptGenerator(config=hpc_config).save(
        str(INPUT_DIR / "submit_flash.sh"), "slurm", par_file=par_filename,
    )
    result["script_hpc"] = str(INPUT_DIR / "submit_flash.sh")
    log(f"    submit_flash.sh ✓")

    # ── 8b. 安装本地 F90 覆盖副本并修补 shell 复制链 ──────
    _templates = SCRIPT_DIR / "flash_input_templates"
    _overrides = ["Driver_evolveFlash.F90", "Driver_sourceTerms.F90", "RadTrans.F90",
                  "Simulation_adjustEvolution.F90", "IO_outputInitial.F90",
                  "IO_outputFinal.F90"]
    for _name in _overrides:
        _src = _templates / _name
        if _src.exists():
            shutil.copy2(_src, INPUT_DIR / _name)
    for _script_name in ("run_flash.sh", "submit_flash.sh"):
        _sp = INPUT_DIR / _script_name
        if not _sp.exists():
            continue
        _text = _sp.read_text(encoding="utf-8", errors="replace")
        _needle = 'cp "$SCRIPT_DIR"/Simulation_*.F90 "$SIM_SRC_DIR"/'
        if _needle in _text and "Driver_evolveFlash.F90" not in _text.split("SIM_SRC_DIR")[1][:500]:
            _add = _needle + "\n" + "\n".join(
                f'cp "$SCRIPT_DIR"/{_n} "$SIM_SRC_DIR"/' for _n in _overrides)
            _text = _text.replace(_needle, _add)
        # setup后重新覆盖：setup会把 SimulationMain 同名文件改成源码软链
        _setup_line = "    eval $SETUP_CMD\n"
        if _setup_line in _text and "post-setup override" not in _text:
            _post = _setup_line + "    echo \"  post-setup override: local F90 copies\"\n"
            for _n in _overrides:
                _post += f'    cp "$SCRIPT_DIR"/{_n} "$SIM_SRC_DIR"/\n'
            _text = _text.replace(_setup_line, _post, 1)
        _text = _text.replace("\r\n", "\n")
        _sp.write_text(_text, encoding="utf-8", newline="\n")
    log("    本地 F90 覆盖副本已安装并写入 shell 复制链 ✓")

    # ── 9. 预诊断图 (激光脉冲 + 初始密度分层, gen_checker.ploter) ──
    log("  [9/9] 生成预诊断图 (gen_checker.ploter)...", "STEP")
    try:
        import numpy as np
        from flash.input_gen.gen_checker.ploter import PulsePlotter, DensityPlotter

        # (a) 激光脉冲时间-功率曲线 (ed_time_1_* / ed_power_1_*, s / W)
        _pulse = pulse_from_params(LAYER_TRACER_BASELINE)
        _pulse_t = np.asarray(_pulse["times"], dtype=float)
        _pulse_p = np.asarray(_pulse["powers"], dtype=float)
        if _pulse_t.size and _pulse_p.size:
            times_ns = _pulse_t * 1e9
            powers_w = _pulse_p
            PulsePlotter().plot_pulse(
                times_ns, powers_w,
                title=f"Laser Pulse ({_pulse_t.size} sections)",
                save_path=INPUT_DIR / "pre_diag_laser_pulse.png",
                beam_label="Beam 1 (0.351 um)")
            log(f"    pre_diag_laser_pulse.png ✓ ({_pulse_t.size} sections)")
            result["pre_diag_laser"] = str(INPUT_DIR / "pre_diag_laser_pulse.png")

        # (b) 初始密度分层 (GridBuilder 均匀采样 + 区域边界标注)
        xs, dens1d, _ = builder.sample_1d(n_points=4000)
        bounds = [("shld", 0.0), ("samp", delta_cm), ("tar1", L1),
                  ("samp", L1 + delta_cm), ("tar2", L2), ("samp", L2 + delta_cm),
                  ("tar3", L3), ("samp", L3 + delta_cm),
                  ("tar4", L4), ("samp", L4 + delta_cm),
                  ("tar6", L6), ("samp", L6 + delta_cm),
                  ("end", L6 + delta_cm + D)]
        DensityPlotter().plot_1d(
            xs, dens1d, region_boundaries=list(bounds),
            title="Initial Density Layers (VCH_ml_de2um)",
            save_path=INPUT_DIR / "pre_diag_initial_density.png")
        log(f"    pre_diag_initial_density.png ✓")
        result["pre_diag_density"] = str(INPUT_DIR / "pre_diag_initial_density.png")
    except Exception as exc:  # noqa: BLE001
        log(f"预诊断图生成失败 (不影响仿真): {exc}", "WARN")

    log(f"  输入文件总数: {len(result)}", "OK")
    return result


# ── 分析: 数据提取助手 (经 flash/output_pro, 默认 yt 模式) ──
def _load_leaf_profile(plt_path: Path, var: str = "dens"):
    """经 flash.output_pro 提取单变量剖面 (叶子块, 默认 yt 模式)。

    使用 FlashDataLoader.load(extraction_mode="yt") — 该路径走
    FlashHDF5File.extract_var_with_yt，只取 node_type==1 的叶子块。
    注意: 不带 extraction_mode 的默认 load() 走 read_var，不过滤非叶子
    父块，在物性界面会产生陈旧粗网格混合值伪影，勿用于剖面分析。

    Returns:
        (time_s, x_cm, values)；读取失败返回 (0.0, None, None)。
    """
    import numpy as np
    from flash.output_pro.loader import FlashDataLoader
    try:
        c = FlashDataLoader(str(plt_path)).load(
            compute_derived=False, extraction_mode="yt")
        x = np.asarray(c.x).ravel()
        v = c.data.get(var)
        if v is None or x.size == 0:
            return 0.0, None, None
        return float(c.simulation_time), x, np.asarray(v).ravel()
    except Exception as exc:  # noqa: BLE001
        log(f"    读取失败 {plt_path.name}: {exc}", "WARN")
        return 0.0, None, None


# ── 分析: dens 时空图 ─────────────────────────────────────
def plot_density_timespace(outdir: Path, save_path: Path) -> int:
    """读取全部 plt HDF5，制作 dens(x,t) 时空彩图。

    Returns:
        成功写入的 plt 文件数。
    """
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt_files = sorted(outdir.glob("*plt_cnt*")) or sorted(outdir.glob("*plt*"))
    # 排除 tmax 强制输出的 "forced" 帧，避免打乱时间顺序
    plt_files = [f for f in plt_files if "forced" not in f.name]
    if not plt_files:
        log(f"无 plt 文件: {outdir}", "WARN")
        return 0

    records: List[tuple] = []
    xmin = xmax = None
    for f in plt_files:
        t, x, d = _load_leaf_profile(f, "dens")
        if x is None or x.size == 0 or d.size == 0:
            continue
        if xmin is None or x.min() < xmin:
            xmin = x.min()
        if xmax is None or x.max() > xmax:
            xmax = x.max()
        records.append((float(t), x, d))

    if xmin is None or not records:
        log("未能读取密度剖面", "WARN")
        return 0
    if len(records) < 2:
        log(f"仅 {len(records)} 个非 forced plt 帧 (tmax 极小验证运行的正常情况), "
            "单帧无法构成时空图, 跳过 dens_timespace.png", "WARN")
        return len(records)

    # 按仿真时间升序排列
    records.sort(key=lambda r: r[0])
    times = [r[0] for r in records]

    # 公共 x 网格：取所有帧的最大分辨率长度，插值对齐后组 2D 数组
    x_common = np.linspace(xmin, xmax, 4096)
    dens = np.empty((len(records), x_common.size))
    for i, (_, x_i, d_i) in enumerate(records):
        dens[i] = np.interp(x_common, x_i, d_i, left=np.nan, right=np.nan)

    dens_log = np.log10(np.maximum(dens, 1.0e-30))

    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 6))
    t = np.asarray(times)
    X, T = np.meshgrid(x_common, t)
    pc = ax.pcolormesh(X * 1e4, T * 1e9, dens_log, shading="auto", cmap="viridis")
    cbar = fig.colorbar(pc, ax=ax)
    cbar.set_label(r"$\log_{10}(\rho)$ [g/cm$^3$]")
    ax.set_xlabel(r"x [$\mu$m]")
    ax.set_ylabel("t [ns]")
    ax.set_title("Density x-t map (VCH_ml_de2um)")
    fig.tight_layout()
    fig.savefig(str(save_path), dpi=150)
    plt.close(fig)
    log(f"    {save_path.name} ✓ ({len(plt_files)} plt files)")
    return len(plt_files)


# ── 分析: 不同时刻密度剖面线图 ────────────────────────────
def plot_density_profiles(outdir: Path, save_path: Path,
                          zoom_range=(-5.0, 10.0)) -> int:
    """读取全部 plt HDF5，绘制不同时刻的密度空间分布线图。

    布局: 左 = 全域总览; 右 = x∈zoom_range (um) 局部放大。
    对数 y 轴密度 (g/cm^3)，线性 x 轴位置 (um)，
    线颜色按仿真时间渐变 (viridis)，用于快速判断初始场搭建是否正确。

    Returns:
        成功读取的 plt 文件数。
    """
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # PPT 级绘图规范: 全英文 + 大字号 + 粗线 + 高分辨率
    plt.rcParams.update({
        "font.size": 20, "axes.titlesize": 24, "axes.labelsize": 22,
        "xtick.labelsize": 20, "ytick.labelsize": 20, "legend.fontsize": 18,
        "axes.linewidth": 2.0, "xtick.major.width": 2.0,
        "ytick.major.width": 2.0, "font.family": "DejaVu Sans",
    })

    plt_files = sorted(outdir.glob("*plt_cnt*")) or sorted(outdir.glob("*plt*"))
    if not plt_files:
        log(f"无 plt 文件: {outdir}", "WARN")
        return 0

    records: List[tuple] = []
    for f in plt_files:
        t, x, d = _load_leaf_profile(f, "dens")
        if x is None or x.size == 0 or d.size == 0:
            continue
        records.append((float(t), x, d))
    if not records:
        log("未能读取密度剖面", "WARN")
        return 0

    # 按仿真时间升序, 颜色随时间渐变
    records.sort(key=lambda r: r[0])
    times = np.array([r[0] for r in records])
    t_min, t_span = times.min(), max(times.max() - times.min(), 1.0e-30)
    cmap = plt.get_cmap("viridis")

    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(17, 6.5), constrained_layout=True)
    for ax, xlim, title in (
        (axes[0], None, "Full domain"),
        (axes[1], zoom_range, f"Zoom x = [{zoom_range[0]:.0f}, {zoom_range[1]:.0f}] " + r"$\mu$m"),
    ):
        for (t, x, d) in records:
            frac = 0.05 + 0.90 * (t - t_min) / t_span
            m = d > 0
            ax.semilogy(x[m] * 1e4, d[m], lw=2.2, color=cmap(frac),
                        label=f"t = {t * 1e9:.4g} ns")
        ax.set_xlabel(r"x [$\mu$m]")
        ax.set_ylabel(r"Density [g/cm$^3$]")
        ax.set_title(title)
        ax.set_xlim(xlim)
        ax.grid(True, which="both", alpha=0.25, lw=0.8)
    # 图例只放右图 (时间条目相同, 避免重复)
    axes[1].legend(loc="upper left", fontsize=16, framealpha=0.9, ncol=2)
    fig.suptitle("Density profiles at different times (VCH_ml_de2um)",
                 fontsize=24, fontweight="bold")
    fig.savefig(str(save_path), dpi=450)
    plt.close(fig)
    log(f"    {save_path.name} ✓ ({len(records)} plt files)")
    return len(records)


# ── 分析: 物种标记空间分布 (局部放大, 线性 y 轴) ──────────
def plot_species_zoom(outdir: Path, save_path: Path,
                      zoom_range=(-5.0, 10.0),
                      species=None) -> int:
    """读取叶子块物种质量分数，绘制局部放大 (默认 [-5,10] µm) 的
    各物种 (cham/shld/samp/tar1/tar2) 空间分布，线性 y 轴。

    快速核对多薄层物种标记初始化是否正确——每个空间位置应恰有
    一个物种为 1 (纯 cells 0/1 阶跃)；tar1/tar2/tar3/tar4/tar6 分别在
    L1/L2/L3/L4/L6 处厚度 delta 的薄层内为 1。

    Returns:
        成功读取的 plt 文件数。
    """
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if species is None:
        species = tuple(SPECIES_LIST)

    plt.rcParams.update({
        "font.size": 20, "axes.titlesize": 24, "axes.labelsize": 22,
        "xtick.labelsize": 20, "ytick.labelsize": 20, "legend.fontsize": 18,
        "axes.linewidth": 2.0, "xtick.major.width": 2.0,
        "ytick.major.width": 2.0, "font.family": "DejaVu Sans",
    })

    plt_files = sorted(outdir.glob("*plt_cnt*")) or sorted(outdir.glob("*plt*"))
    if not plt_files:
        log(f"无 plt 文件: {outdir}", "WARN")
        return 0

    colors = {"cham": "tab:blue", "shld": "tab:green", "samp": "tab:red",
              "tar1": "tab:purple", "tar2": "tab:orange", "tar3": "tab:brown",
              "tar4": "tab:olive", "tar6": "tab:pink"}
    styles = {"cham": "-", "shld": "--", "samp": "-",
              "tar1": "-.", "tar2": ":", "tar3": (0, (3, 1, 1, 1)),
              "tar4": (0, (5, 1)), "tar6": (0, (1, 1))}

    from flash.output_pro.loader import FlashDataLoader
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 6.5), constrained_layout=True)
    n_read = 0
    for f in plt_files:
        try:
            c = FlashDataLoader(str(f)).load(
                compute_derived=False, extraction_mode="yt")
        except Exception as exc:  # noqa: BLE001
            log(f"    跳过 {f.name}: {exc}", "WARN")
            continue
        x = np.asarray(c.x).ravel()
        cols = {sp: np.asarray(c.data[sp]).ravel()
                for sp in species if sp in c.data}
        if x.size == 0 or not cols:
            continue
        n_read += 1
        t = float(c.simulation_time)
        m = (x * 1e4 >= zoom_range[0]) & (x * 1e4 <= zoom_range[1])
        if not np.any(m):
            continue
        for sp in species:
            if sp not in cols:
                continue
            ax.plot(x[m] * 1e4, cols[sp][m], lw=2.4, color=colors.get(sp),
                    ls=styles.get(sp, "-"),
                    label=f"{sp} (t = {t * 1e9:.4g} ns)")
    ax.set_xlabel(r"x [$\mu$m]")
    ax.set_ylabel("Mass fraction")
    ax.set_ylim(-0.05, 1.1)
    ax.set_xlim(zoom_range)
    ax.set_title(f"Species distribution, x = [{zoom_range[0]:.0f}, "
                 f"{zoom_range[1]:.0f}] " + r"$\mu$m (linear y)")
    ax.grid(True, alpha=0.3, lw=0.8)
    ax.legend(loc="center right", fontsize=17, framealpha=0.9)
    fig.suptitle("Species markers (VCH_ml_de2um)", fontsize=24,
                 fontweight="bold")
    fig.savefig(str(save_path), dpi=450)
    plt.close(fig)
    log(f"    {save_path.name} ✓ ({n_read} plt files)")
    return n_read


# ── 分析: 物种组分时空演化系列图 (全线性坐标) ─────────────
def plot_species_timespace(outdir: Path, save_path: Path,
                           xlim=(-20.0, 60.0)) -> int:
    """绘制 cham/shld/samp/tar1/tar2/tar3 组分随时间演化的系列时空图。

    布局: 6 个纵排面板 (每物种一个), 共享坐标轴。
    全部线性坐标: y = 时间 [ns], x = 位置 [um], 颜色 = 物种质量分数 (0-1)。

    Returns:
        成功读取的 plt 文件数。
    """
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from flash.output_pro.loader import FlashDataLoader

    plt.rcParams.update({
        "font.size": 16, "axes.titlesize": 18, "axes.labelsize": 17,
        "xtick.labelsize": 15, "ytick.labelsize": 15,
        "axes.linewidth": 1.8, "font.family": "DejaVu Sans",
    })

    plt_files = sorted(outdir.glob("*plt_cnt*"))
    plt_files = [f for f in plt_files if "forced" not in f.name]
    if len(plt_files) < 2:
        log(f"非 forced plt 少于 2 帧 ({len(plt_files)}), 跳过物种时空图", "WARN")
        return len(plt_files)

    records: List[tuple] = []
    xmin = xmax = None
    for f in plt_files:
        try:
            c = FlashDataLoader(str(f)).load(
                compute_derived=False, extraction_mode="yt")
        except Exception as exc:  # noqa: BLE001
            log(f"    跳过 {f.name}: {exc}", "WARN")
            continue
        x = np.asarray(c.x).ravel()
        if x.size == 0:
            continue
        if xmin is None or x.min() < xmin:
            xmin = x.min()
        if xmax is None or x.max() > xmax:
            xmax = x.max()
        frac = {sp: np.asarray(c.data[sp]).ravel()
                for sp in SPECIES_LIST if sp in c.data}
        records.append((float(c.simulation_time), x, frac))
    if len(records) < 2:
        log("有效帧不足, 跳过物种时空图", "WARN")
        return 0

    records.sort(key=lambda r: r[0])
    species = [sp for sp in SPECIES_LIST
               if all(sp in r[2] for r in records)]
    t = np.array([r[0] for r in records]) * 1e9          # ns
    x_common = np.linspace(xmin, xmax, 1600)             # cm
    fields = {sp: np.empty((len(records), x_common.size))
              for sp in species}
    for i, (_, x_i, frac) in enumerate(records):
        o = np.argsort(x_i)
        for sp in species:
            fields[sp][i] = np.interp(x_common, x_i[o], frac[sp][o],
                                      left=np.nan, right=np.nan)
    X_um, T_ns = np.meshgrid(x_common * 1e4, t)

    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(len(species), 1, figsize=(10, 2.6 * len(species)),
                             sharex=True, constrained_layout=True)
    axes = np.atleast_1d(axes)
    for ax, sp in zip(axes, species):
        pc = ax.pcolormesh(X_um, T_ns, fields[sp], shading="auto",
                           cmap="viridis", vmin=0.0, vmax=1.0)
        ax.set_ylabel("t [ns]")
        ax.set_title(sp, loc="left", fontsize=15, fontweight="bold")
        ax.set_xlim(xlim)
        cb = fig.colorbar(pc, ax=ax, pad=0.01)
        cb.set_label(f"{sp} fraction", fontsize=13)
    axes[-1].set_xlabel(r"x [$\mu$m]")
    fig.suptitle("Species fraction x-t maps (VCH_ml_de2um, linear)",
                 fontsize=18, fontweight="bold")
    fig.savefig(str(save_path), dpi=300)
    plt.close(fig)
    log(f"    {save_path.name} ✓ ({len(records)} frames, {len(species)} species)")
    return len(records)


# ── 分析统一入口 (WSL 本地) ───────────────────────────────
def analyze_local_all(outdir: Path, save_path: Path) -> int:
    """WSL 本地分析: dens 时空彩图 + 密度剖面 + 物种分布 + 物种时空系列图。"""
    n = plot_density_timespace(outdir, save_path)
    try:
        plot_density_profiles(outdir, save_path.parent / "dens_profiles.png")
    except Exception as exc:  # noqa: BLE001
        log(f"密度剖面线图生成失败: {exc}", "WARN")
    try:
        plot_species_zoom(outdir, save_path.parent / "species_zoom.png")
    except Exception as exc:  # noqa: BLE001
        log(f"物种分布放大图生成失败: {exc}", "WARN")
    try:
        plot_species_timespace(outdir, save_path.parent / "species_timespace.png")
    except Exception as exc:  # noqa: BLE001
        log(f"物种时空系列图生成失败: {exc}", "WARN")
    return n


# ── HPC 远程分析命令 ──────────────────────────────────────
def remote_analysis_cmd(outdir: str) -> str:
    """超算端绘图分析 (脚本已由 runner 上传至 analysis 目录)。"""
    return (
        "source /public1/soft/modules/module.sh >/dev/null 2>&1; "
        "module purge >/dev/null 2>&1; module load python/3.9.6 >/dev/null 2>&1; "
        "export PYTHONIOENCODING=utf-8 && "
        f"python VCH_ml_de2um_ecl_remote_analysis.py "
        f"--outdir {outdir} --save dens_timespace.png --json summary.json 2>&1"
    )


def purge_plt_outputs(base_dir: Path) -> int:
    """删除 FLASH 强制写出的初始/收尾 plotfile（par 无法关闭 IO_outputInitial）。

    `plotFileIntervalTime/Step` 与 `ignoreForcedPlot` 已关闭所有常规/强制触发，
    但 FLASH 4.8 仍在 Driver_initFlash 与 tmax 收尾各写一个非 forced plt。
    本函数只清理真的 HDF5 plotfile，不影响 chk 与分析 PNG。
    """
    import shutil
    trash = Path(os.environ.get("TEMP", "/tmp")) / "VCH_ml_de2um_ecl_plt_trash"
    trash.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in base_dir.rglob("*_hdf5_plt_*"):
        dst = trash / f"{p.parent.name}_{p.name}"
        if dst.exists():
            continue
        shutil.move(str(p), str(dst))
        n += 1
    return n


def install_ecl_overrides() -> None:
    """每次运行前强制安装覆盖件，幂等修补 shell，并加入 map 唯一短名补丁。"""
    templates = SCRIPT_DIR / "flash_input_templates"
    overrides = [
        "Driver_evolveFlash.F90", "Driver_sourceTerms.F90", "RadTrans.F90",
        "Simulation_adjustEvolution.F90", "IO_outputInitial.F90",
        "IO_outputFinal.F90", "patch_flash_maps.py", "io_h5create_dataset.c",
    ]
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in overrides:
        src = templates / name
        if src.exists():
            shutil.copy2(src, INPUT_DIR / name)
    for script_name in ("run_flash.sh", "submit_flash.sh"):
        sp = INPUT_DIR / script_name
        if not sp.exists():
            continue
        text = sp.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        # 清理历史重复复制块，确保幂等
        drop_prefixes = [f'cp "$SCRIPT_DIR"/{n} "$SIM_SRC_DIR"/' for n in overrides]
        lines = []
        for line in text.splitlines():
            if any(line.strip() == d for d in drop_prefixes):
                continue
            if "post-setup override" in line:
                continue
            if "patch_flash_maps.py" in line and line.strip().startswith("python3"):
                continue
            if "ECL_BOUNDS" in line or "fcheck=bounds" in line:
                continue
            if "_ecl_a=" in line or "_ecl_b=" in line or "override md5 mismatch" in line:
                continue
            if line.strip() in ('rm -f "$FLASH_HOME/$OBJ_DIR/io_h5create_dataset.c"',
                                'cp "$SCRIPT_DIR/io_h5create_dataset.c" "$FLASH_HOME/$OBJ_DIR/"'):
                continue
            lines.append(line)
        text = "\n".join(lines) + "\n"
        setup_line = "    eval $SETUP_CMD\n"
        if setup_line not in text:
            raise RuntimeError(f"{script_name}: setup line not found")
        post = setup_line + '    echo "  post-setup override: local F90 + unique map names"\n'
        for n in overrides:
            if n == "io_h5create_dataset.c":
                post += ('    rm -f "$FLASH_HOME/$OBJ_DIR/io_h5create_dataset.c"\n'
                         '    cp "$SCRIPT_DIR/io_h5create_dataset.c" "$FLASH_HOME/$OBJ_DIR/"\n'
                         '    _ecl_a=$(md5sum "$SCRIPT_DIR/io_h5create_dataset.c" | cut -d" " -f1)\n'
                         '    _ecl_b=$(md5sum "$FLASH_HOME/$OBJ_DIR/io_h5create_dataset.c" | cut -d" " -f1)\n')
            else:
                post += f'    cp "$SCRIPT_DIR"/{n} "$SIM_SRC_DIR"/\n'
                post += (f'    _ecl_a=$(md5sum "$SCRIPT_DIR"/{n} | cut -d" " -f1)\n'
                         f'    _ecl_b=$(md5sum "$SIM_SRC_DIR"/{n} | cut -d" " -f1)\n')
            post += '    [ "$_ecl_a" = "$_ecl_b" ] || { echo "override md5 mismatch: ' + n + '"; exit 1; }\n'
        post += ('    python3 "$SCRIPT_DIR/patch_flash_maps.py" "$FLASH_HOME/$OBJ_DIR" || exit 1\n')
        if script_name == "run_flash.sh":
            post += ('    echo "FFLAGS += -fcheck=bounds -fbacktrace" >> "$FLASH_HOME/$OBJ_DIR/Makefile"\n')
        text = text.replace(setup_line, post, 1)
        sp.write_text(text, encoding="utf-8", newline="\n")


def _par_settings_ok(cfg: Dict[str, Any]) -> bool:
    """检查已生成 par 的 tmax 与输出间隔设置是否与当前 cfg 一致。

    旧守卫只看 tmax；输出间隔/密度变更后会静默沿用旧 par，故此处
    同时校验 4 个输出键 (Time 与 Step 双通道)。相对容差 1e-12。
    """
    import re as _re
    p = INPUT_DIR / PAR_FILENAME
    if not p.exists():
        return False
    want = {
        "tmax": cfg["tmax"],
        "checkpointFileIntervalTime": cfg["checkpoint_interval_s"],
        "checkpointFileIntervalStep": cfg["output_interval_steps_disabled"],
        "plotFileIntervalTime": cfg["plot_interval_time"],
        "plotFileIntervalStep": cfg["output_interval_steps_disabled"],
        "lrefine_max": 9, "lrefine_min": 9, "lrefine_min_init": 9,
        "nrefs": 2000000000,
    }
    want_l = {k.lower(): v for k, v in want.items()}
    got: Dict[str, float] = {}
    text = p.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        m = _re.match(r"^\s*([A-Za-z_]\w*)\s*=\s*([0-9.eE+-]+)", line.split("#")[0])
        if m and m.group(1).lower() in want_l:
            try:
                got[m.group(1).lower()] = float(m.group(2))
            except ValueError:
                return False
    if len(got) != len(want_l):
        return False
    if not _re.search(r"^\s*ignoreForcedPlot\s*=\s*\.true\.", text,
                      _re.M | _re.I):
        return False
    return all(abs(got[k] - v) <= 1e-12 * max(abs(v), 1.0)
               for k, v in want_l.items())


def main():
    import argparse
    ap = argparse.ArgumentParser(description="VCH_ml_de2um_ecl (wsl/hpc 一键切换)")
    ap.add_argument(
        "action", nargs="?", default=None,
        help="hpc 分阶段动作: all/upload/submit/monitor/analyze/download/status "
             "(默认按 RUN_MODE 完整运行)",
    )
    ap.add_argument(
        "--wait", type=int, default=0, help="hpc monitor 等待秒数 (默认不阻塞轮询一次)",
    )
    ap.add_argument(
        "--tmax", type=float, default=None,
        help="覆盖仿真结束时间 (s); 默认用 config_constants 中的规范值",
    )
    args = ap.parse_args()

    print("\n" + "=" * 65)
    print(" FLASH VCH_ml_de2um Simulation (multi-layer, tar2 rho=4.54)")
    print(f" {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    cfg = dict(config_constants)
    if args.tmax is not None:
        cfg["tmax"] = args.tmax
        log(f"tmax 覆盖: {cfg['tmax']:.3e} s", "OK")
    print(f"\n  参数配置:")
    print(f"    域: [{cfg['xmin']}, {cfg['xmax']}] cm")
    print(f"    分层: shld[V 0.1um] | samp | tar1@{cfg['L1_um']}um | samp | "
          f"tar2@{cfg['L2_um']}um (CH rho=4.54) | samp | tar3@{cfg['L3_um']}um | samp | "
          f"tar4@{cfg['L4_um']}um | samp | tar6@{cfg['L6_um']}um | samp D={cfg['D_um']}um")
    print(f"    物种(8): cham,shld,samp,tar1,tar2,tar3,tar4,tar6; "
          f"tar2 高密度 4.54 g/cm3 (CH), 其余固体层常温固体密度")
    print(f"    维度: {cfg['dimension']}D, tmax={cfg['tmax']:.1e} s")
    print("=" * 65)

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        from flash.input_gen.gen_checker import DependencyChecker
        missing = DependencyChecker(INPUT_DIR).missing_standard()
        if missing or not _par_settings_ok(cfg):
            if missing:
                log(f"缺失 {len(missing)} 项必须文件: {missing}", "WARN")
            else:
                log("par 中 tmax/输出间隔与当前配置不符, 重新生成输入文件", "INFO")
            log("调用 input_gen 生成器生成必须文件 ...", "INFO")
            generate_input_files(cfg)
        else:
            log("FLASH 仿真必须文件已就绪，无需重新生成", "OK")
        install_ecl_overrides()
    except Exception as e:
        log(f"输入文件检查/生成失败: {e}", "ERROR")
        import traceback
        traceback.print_exc()
        return False

    from flash.scenarios.core.runner import (
        HpcRunner, HpcSpec, WslSpec, resolve_run_mode, run_wsl, user_flash_home,
    )

    if args.action:
        run_mode = "hpc"
        log(f"分阶段动作: {args.action} (hpc)", "OK")
    else:
        run_mode = resolve_run_mode(RUN_MODE)
        log(f"运行模式: {run_mode}", "OK")

    if run_mode == "wsl":
        wsl_spec = WslSpec(
            input_dir=INPUT_DIR, output_dir=OUTPUT_DIR, plots_dir=PLOTS_DIR,
            objdir=f"{SIM_USER_DIR}/{SIM_NAME}",
            analyze_local=analyze_local_all,
            flash_home=user_flash_home(),
            outputfiles_dir=OUTPUT_DIR / "outputfiles",
        )
        ok = run_wsl(wsl_spec, cfg)
        if ok:
            n = purge_plt_outputs(OUTPUT_DIR)
            if n:
                log(f"已清理 {n} 个 FLASH 强制 plotfile（par 无法关闭）", "INFO")
        return ok

    hpc_spec = HpcSpec(
        name="VCH_ml_de2um_ecl",
        input_dir=INPUT_DIR, output_dir=OUTPUT_DIR, plots_dir=PLOTS_DIR,
        objdir=f"{SIM_USER_DIR}/{SIM_NAME}", flash_home=user_flash_home(),
        work_base=f"{user_flash_home()}/AI/Aitemp",
        remote_analysis_script="VCH_ml_de2um_ecl_remote_analysis.py",
        remote_analysis_cmd=remote_analysis_cmd,
        # chk-only 全量回收（显式写明，防止默认值变化）
        frames=0, with_plt=False,
    )
    runner = HpcRunner(hpc_spec)
    if args.action:
        ok = runner.staged(args.action, wait_seconds=args.wait or None)
    else:
        ok = runner.all(cfg)
    if ok and args.action in (None, "all", "download"):
        n = purge_plt_outputs(OUTPUT_DIR)
        if n:
            log(f"已清理 {n} 个残留 plotfile", "INFO")
    return ok


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
