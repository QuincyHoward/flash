"""vti_cartesian2d_one_2um_ug — 2 µm VTi 二维 Cartesian +ug 均匀网格变体。

与 AMR 版本不同：本场景使用 `+ug -nofbs`，无 AMR、无 Grid_markRefineDerefine。
x 为激光/层堆叠方向 [-300,75] µm；y 为横向 [-600,600] µm；激光沿 +x 正入射。
功率仍保持 VTiOld2 的 82 点 1D 强度曲线，按 A=π(0.05 cm)^2 换成 3D 等效功率。
"""
from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

_HERE = Path(__file__).resolve().parent
_REPO = _HERE
for _ in range(12):
    if (_REPO / "pyproject.toml").is_file():
        break
    _REPO = _REPO.parent
else:
    raise RuntimeError("vti_cartesian2d_one_2um_ug: 无法定位仓库根 (需 pyproject.toml)")
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from flash.scenarios.core.engine.base import SimulationScenario  # noqa: E402
from flash.scenarios.core.engine.simulator import FlashSimulatorEngine  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ── 真相源资产 ─────────────────────────────────────────────────────
_VTI_OLD = _HERE.parent / "VTi_oldstyle"
OLD_PAR = _VTI_OLD / "ref" / "flash.par"
SETUP_PARAMS = _VTI_OLD / "ref" / "setup_params.VTiOld2"
CN4_ROOT = _VTI_OLD / "flash_input" / "VTiOld2" / "run_000001"
CN4_TABLES = (
    "He-BADGER-TOPS-Final.cn4",
    "V-BADGER-TOPS.cn4",
    "CH-QC-1-001.cn4",
    "Ti-BADGER-TOPS.cn4",
)

# ── 几何与功率常量 ─────────────────────────────────────────────────
XMIN_CM, XMAX_CM = -0.03, 0.0075          # x: [-300, 75] µm
YMIN_CM, YMAX_CM = -0.06, 0.06            # y: [-600, 600] µm
SPOT_RADIUS_CM = 0.05                     # 500 µm
SPOT_AREA_CM2 = math.pi * SPOT_RADIUS_CM**2
LENS_X_CM = -0.05
TARGET_X_CM = 0.0

DEFAULT_TMAX = 1.6e-9
ENV_TMAX_NAME = "VTI_2UM_UG_TMAX"
_TMAX_ENV = os.environ.get(ENV_TMAX_NAME, "").strip()
ENV_IPROCS_NAME = "VTI_2UM_UG_IPROCS"
ENV_JPROCS_NAME = "VTI_2UM_UG_JPROCS"


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} 必须是整数，得到 {raw!r}") from exc
    if value <= 0:
        raise RuntimeError(f"{name} 必须为正整数，得到 {value}")
    return value


# UG non-fixed-block mode: Nx=iGridSize, Ny=jGridSize; ntasks=iProcs*jProcs.
IGRID_SIZE = 18750                        # dx = 375 µm / 18750 = 0.02 µm
JGRID_SIZE = 1200                         # dy = 1200 µm / 1200 = 1.0 µm
IPROCS = _env_int(ENV_IPROCS_NAME, 24)    # 默认 96 MPI tasks；候选拓扑由环境变量覆盖
JPROCS = _env_int(ENV_JPROCS_NAME, 4)
UG_NTASKS = IPROCS * JPROCS

# 2 µm CH 的 1D 层边界（cm）；V/Ti 厚度均 1.0e-5 cm
BOUND1_CM = 0.0
BOUND2_CM = 1.0e-5
BOUND3_CM = 2.1e-4
BOUND4_CM = 2.2e-4
BOUND5_CM = 5.22e-3

SETUP_ARGS = (
    "-2d +cartesian +ug -nofbs +hdf5typeio "
    "species=cham,targ,shld,samp +mtmmmt +laser +uhd3t +mgd "
    "mgd_meshgroups=10 ed_maxBeams=1 ed_maxPulseSections=300"
)

SCENE_SPEC = {
    "geometry": "cartesian",
    "grid": "uniform (+ug -nofbs, no AMR)",
    "axis": "x=laser/stack, y=transverse",
    "domain_x_um": [-300.0, 75.0],
    "domain_y_um": [-600.0, 600.0],
    "dx_um": 0.02,
    "dy_um": 1.0,
    "spot_radius_um": 500.0,
    "beam_count": 1,
    "incidence_deg": 0.0,
    "power_unit": "W (3D equivalent, converted by FLASH to W/cm)",
    "spot_area_cm2": SPOT_AREA_CM2,
}

REQUESTS_BLOCK = """REQUIRES Driver
REQUIRES physics/Hydro

USESETUPVARS ThreeT

IF ThreeT
   REQUESTS physics/Diffuse/DiffuseMain/Unsplit

   REQUESTS physics/sourceTerms/Heatexchange/HeatexchangeMain/Spitzer
   REQUESTS physics/materialProperties/Conductivity/ConductivityMain/SpitzerHighZ
ENDIF

DATAFILES He-BADGER-TOPS-Final.cn4
DATAFILES V-BADGER-TOPS.cn4
DATAFILES CH-QC-1-001.cn4
DATAFILES Ti-BADGER-TOPS.cn4
"""

SIM_INPUT_TEXT: Dict[str, str] = {
    "Makefile": "Simulation += Simulation_data.o\n",
    "Simulation_data.F90": r'''module Simulation_data
  implicit none
#include "constants.h"
  real, save :: sim_targetHeight, sim_shldRadius, sim_sampRadius
  real, save :: sim_targetRadius, sim_sampHeight
  real, save :: sim_rhoCham, sim_rhoShld, sim_rhoSamp, sim_rhoTarg
  real, save :: sim_teleCham, sim_tionCham, sim_tradCham
  real, save :: sim_teleShld, sim_tionShld, sim_tradShld
  real, save :: sim_teleSamp, sim_tionSamp, sim_tradSamp
  real, save :: sim_teleTarg, sim_tionTarg, sim_tradTarg
  real, save :: sim_smallX
  character(len=MAX_STRING_LENGTH), save :: sim_initGeom
end module Simulation_data
''',
    "Simulation_init.F90": r'''subroutine Simulation_init()
  use Simulation_data
  use RuntimeParameters_interface, ONLY : RuntimeParameters_get
  implicit none
#include "constants.h"
  call RuntimeParameters_get('sim_targetHeight', sim_targetHeight)
  call RuntimeParameters_get('sim_shldRadius', sim_shldRadius)
  call RuntimeParameters_get('sim_sampRadius', sim_sampRadius)
  call RuntimeParameters_get('sim_targetRadius', sim_targetRadius)
  call RuntimeParameters_get('sim_sampHeight', sim_sampHeight)
  call RuntimeParameters_get('sim_rhoCham', sim_rhoCham)
  call RuntimeParameters_get('sim_rhoShld', sim_rhoShld)
  call RuntimeParameters_get('sim_rhoSamp', sim_rhoSamp)
  call RuntimeParameters_get('sim_rhoTarg', sim_rhoTarg)
  call RuntimeParameters_get('sim_teleCham', sim_teleCham)
  call RuntimeParameters_get('sim_tionCham', sim_tionCham)
  call RuntimeParameters_get('sim_tradCham', sim_tradCham)
  call RuntimeParameters_get('sim_teleShld', sim_teleShld)
  call RuntimeParameters_get('sim_tionShld', sim_tionShld)
  call RuntimeParameters_get('sim_tradShld', sim_tradShld)
  call RuntimeParameters_get('sim_teleSamp', sim_teleSamp)
  call RuntimeParameters_get('sim_tionSamp', sim_tionSamp)
  call RuntimeParameters_get('sim_tradSamp', sim_tradSamp)
  call RuntimeParameters_get('sim_teleTarg', sim_teleTarg)
  call RuntimeParameters_get('sim_tionTarg', sim_tionTarg)
  call RuntimeParameters_get('sim_tradTarg', sim_tradTarg)
  call RuntimeParameters_get('smallX', sim_smallX)
  call RuntimeParameters_get('sim_initGeom', sim_initGeom)
end subroutine Simulation_init
''',
    "Simulation_initBlock.F90": r'''!! 2D Cartesian VTi UG: x is stack/laser axis, y is transverse and fully filled.
!! Sub-cell overlap initialization keeps 0.1 um V/Ti layers visible on uniform grid.
subroutine Simulation_initBlock(blockId)
  use Simulation_data
  use Grid_interface, ONLY : Grid_getBlkIndexLimits, Grid_getBlkBoundBox, Grid_putPointData
  use RadTrans_interface, ONLY : RadTrans_mgdEFromT
  implicit none
#include "constants.h"
#include "Flash.h"
  integer, intent(in) :: blockId
  integer :: i, j, k, n, m
  integer :: blkLimits(2, MDIM), blkLimitsGC(2, MDIM), axis(MDIM)
  real, dimension(LOW:HIGH, MDIM) :: boundBox
  real :: rho, tele, tion, trad, tradActual
  real :: b(5), lo(6), hi(6), ovv(6), rk(6), tk(6), tik(6), trk(6)
  real :: dxCell, xl, xr, ov, wsum, yk
  integer :: mk(6)
#ifndef CHAM_SPEC
  integer :: CHAM_SPEC = 1, TARG_SPEC = 2, SHLD_SPEC = 3, SAMP_SPEC = 4
#endif

  call Grid_getBlkIndexLimits(blockId, blkLimits, blkLimitsGC)
  call Grid_getBlkBoundBox(blockId, boundBox)

  b(1) = sim_targetHeight
  b(2) = b(1) + sim_shldRadius
  b(3) = b(2) + sim_sampRadius
  b(4) = b(3) + sim_targetRadius
  b(5) = b(4) + sim_sampHeight

  lo = (/ boundBox(LOW, IAXIS), b(1), b(2), b(3), b(4), b(5) /)
  hi = (/ b(1), b(2), b(3), b(4), b(5), boundBox(HIGH, IAXIS) /)
  mk = (/ CHAM_SPEC, SHLD_SPEC, SAMP_SPEC, TARG_SPEC, SAMP_SPEC, CHAM_SPEC /)
  rk = (/ sim_rhoCham, sim_rhoShld, sim_rhoSamp, sim_rhoTarg, &
          sim_rhoSamp, sim_rhoCham /)
  tk = (/ sim_teleCham, sim_teleShld, sim_teleSamp, sim_teleTarg, &
          sim_teleSamp, sim_teleCham /)
  tik = (/ sim_tionCham, sim_tionShld, sim_tionSamp, sim_tionTarg, &
           sim_tionSamp, sim_tionCham /)
  trk = (/ sim_tradCham, sim_tradShld, sim_tradSamp, sim_tradTarg, &
           sim_tradSamp, sim_tradCham /)

  dxCell = (boundBox(HIGH, IAXIS) - boundBox(LOW, IAXIS)) / &
           real(blkLimits(HIGH, IAXIS) - blkLimits(LOW, IAXIS) + 1)

  do k = blkLimits(LOW, KAXIS), blkLimits(HIGH, KAXIS)
     do j = blkLimits(LOW, JAXIS), blkLimits(HIGH, JAXIS)
        do i = blkLimits(LOW, IAXIS), blkLimits(HIGH, IAXIS)
           axis(IAXIS) = i
           axis(JAXIS) = j
           axis(KAXIS) = k
           xl = boundBox(LOW, IAXIS) + real(i - blkLimits(LOW, IAXIS)) * dxCell
           xr = xl + dxCell

           wsum = 0.0
           rho = 0.0
           tele = 0.0
           tion = 0.0
           trad = 0.0
           ovv = 0.0
           do m = 1, 6
              ov = max(0.0, min(xr, hi(m)) - max(xl, lo(m)))
              ovv(m) = ov
              if (ov <= 0.0) cycle
              wsum = wsum + rk(m) * ov
              rho = rho + rk(m) * ov
              tele = tele + rk(m) * ov * tk(m)
              tion = tion + rk(m) * ov * tik(m)
              trad = trad + rk(m) * ov * trk(m)
           end do
           rho = rho / dxCell
           if (wsum > 0.0) then
              tele = tele / wsum
              tion = tion / wsum
              trad = trad / wsum
           end if

           call Grid_putPointData(blockId, CENTER, DENS_VAR, EXTERIOR, axis, rho)
           call Grid_putPointData(blockId, CENTER, TEMP_VAR, EXTERIOR, axis, tele)
#ifdef FLASH_3T
           call Grid_putPointData(blockId, CENTER, TION_VAR, EXTERIOR, axis, tion)
           call Grid_putPointData(blockId, CENTER, TELE_VAR, EXTERIOR, axis, tele)
           call RadTrans_mgdEFromT(blockId, axis, trad, tradActual)
           call Grid_putPointData(blockId, CENTER, TRAD_VAR, EXTERIOR, axis, tradActual)
#endif
           if (NSPECIES > 0) then
              do n = SPECIES_BEGIN, SPECIES_END
                 yk = 0.0
                 do m = 1, 6
                    if (mk(m) == n) yk = yk + rk(m) * ovv(m)
                 end do
                 if (wsum > 0.0) yk = yk / wsum
                 call Grid_putPointData(blockId, CENTER, n, EXTERIOR, axis, &
                      sim_smallX + (1.0 - real(NSPECIES) * sim_smallX) * yk)
              end do
           end if
        end do
     end do
  end do
end subroutine Simulation_initBlock
''',
}

CONFIG_OVERRIDES: Dict[str, object] = {
    "sim_targetHeight": 0.0,
    "sim_shldRadius": 1.0e-5,
    "sim_sampRadius": 2.0e-4,
    "sim_targetRadius": 1.0e-5,
    "sim_sampHeight": 5.0e-3,
    "sim_rhoCham": 1.0e-6,
    "sim_rhoShld": 6.11,
    "sim_rhoSamp": 1.0,
    "sim_rhoTarg": 4.54,
    "sim_teleCham": 290.11375,
    "sim_tionCham": 290.11375,
    "sim_tradCham": 290.11375,
    "sim_teleShld": 290.11375,
    "sim_tionShld": 290.11375,
    "sim_tradShld": 290.11375,
    "sim_teleSamp": 290.11375,
    "sim_tionSamp": 290.11375,
    "sim_tradSamp": 290.11375,
    "sim_teleTarg": 290.11375,
    "sim_tionTarg": 290.11375,
    "sim_tradTarg": 290.11375,
}

_PARAM_RE = re.compile(
    r"^\s{4}([A-Za-z_]\w*)\s+\[(REAL|STRING|BOOLEAN|INTEGER)\]\s+\[(.*?)\]\s*$"
)
_SPECIES = ("cham", "targ", "shld", "samp")


def _is_sim_param(name: str) -> bool:
    if name.startswith("sim_"):
        return True
    return any(name.startswith(f"{p}_{sp}") for p in ("ms", "eos", "op") for sp in _SPECIES)


def build_config() -> str:
    lines = [REQUESTS_BLOCK.rstrip(), "", "#", "# SimulationMain 私有运行参数 (源自 VTiOld2 setup_params)", "#"]
    n = 0
    for raw in SETUP_PARAMS.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _PARAM_RE.match(raw)
        if not m or not _is_sim_param(m.group(1)):
            continue
        lines.append(f"PARAMETER {m.group(1)} {m.group(2)} {m.group(3).strip()}")
        n += 1
    if n < 150:
        raise RuntimeError(f"VTiOld2 setup_params 抽取参数过少: {n}")
    seen = set()
    for idx, line in enumerate(lines):
        m = re.match(r"^PARAMETER\s+(\w+)\s+(REAL|INTEGER|STRING|BOOLEAN)\s+", line)
        if m and m.group(1) in CONFIG_OVERRIDES:
            key = m.group(1)
            lines[idx] = f"PARAMETER {key} {m.group(2)} {_fmt(CONFIG_OVERRIDES[key])}"
            seen.add(key)
    missing = sorted(set(CONFIG_OVERRIDES) - seen)
    if missing:
        lines += [f"PARAMETER {name} REAL {_fmt(CONFIG_OVERRIDES[name])}" for name in missing]
    return "\n".join(lines) + "\n"


def _fmt(v: object) -> str:
    if isinstance(v, bool):
        return ".true." if v else ".false."
    if isinstance(v, float):
        s = f"{v:.15g}"
        return s if ("." in s or "e" in s.lower()) else s + ".0"
    return str(v)


def load_scaled_pulse(old_par_text: str, spot_radius_cm: float = SPOT_RADIUS_CM) -> Dict[int, float]:
    area = math.pi * spot_radius_cm**2
    out: Dict[int, float] = {}
    pat = re.compile(r"^\s*ed_power_1_(\d+)\s*=\s*([-+0-9.eEdD]+)", re.MULTILINE)
    for m in pat.finditer(old_par_text):
        idx = int(m.group(1))
        old = float(m.group(2).replace("D", "E").replace("d", "e"))
        out[idx] = old * area
    if len(out) != 82:
        raise RuntimeError(f"期望 82 个脉冲点，实际 {len(out)}")
    return out


def _set_param(text: str, key: str, value: object) -> str:
    repl = f"{key} = {_fmt(value)}"
    pat = re.compile(rf"(?m)^\s*{re.escape(key)}\s*=.*$")
    if pat.search(text):
        return pat.sub(lambda _m: repl, text, count=1)
    return text.rstrip() + "\n" + repl + "\n"


def build_par(tmax: float = DEFAULT_TMAX, spot_radius_cm: float = SPOT_RADIUS_CM,
              overrides: Optional[Dict[str, object]] = None) -> str:
    text = OLD_PAR.read_text(encoding="utf-8")
    pulse = load_scaled_pulse(text, spot_radius_cm)
    for idx, power in pulse.items():
        text = _set_param(text, f"ed_power_1_{idx}", power)

    updates: Dict[str, object] = {
        "run_comment": '"VTi_cartesian2d_one_2um_ug UG uniform grid, x-stack, y-spot r=500um"',
        "xmin": XMIN_CM, "xmax": XMAX_CM, "ymin": YMIN_CM, "ymax": YMAX_CM,
        "geometry": '"cartesian"',
        "iGridSize": IGRID_SIZE, "jGridSize": JGRID_SIZE,
        "iProcs": IPROCS, "jProcs": JPROCS,
        "lrefine_max": 1, "lrefine_min": 1, "lrefine_min_init": 1,
        "tmax": tmax, "dtinit": 1.0e-16, "dtmin": 1.0e-16, "dtmax": 1.6e-9,
        # 与 AMR 变体 long06 事故后的稳健口径一致：避免 hy_uhd 零/虚声速中止
        "cfl": 0.1,
        "RiemannSolver": '"LLF"',
        "use_hybridOrder": ".false.",
        "checkpointFileIntervalTime": 1.0e-11,
        "checkpointFileIntervalStep": 2000000000,
        "plotFileIntervalTime": 0.0,
        "plotFileIntervalStep": 2000000000,
        "ignoreForcedPlot": ".true.",
        "xl_boundary_type": '"outflow"', "xr_boundary_type": '"outflow"',
        "yl_boundary_type": '"outflow"', "yr_boundary_type": '"outflow"',
        "diff_eleYlBoundaryType": '"neumann"', "diff_eleYrBoundaryType": '"neumann"',
        "rt_mgdYlBoundaryType": '"vacuum"', "rt_mgdYrBoundaryType": '"vacuum"',
        "ed_lensX_1": LENS_X_CM, "ed_targetX_1": TARGET_X_CM,
        "ed_lensY_1": 0.0, "ed_targetY_1": 0.0,
        "ed_lensZ_1": 0.0, "ed_targetZ_1": 0.0,
        "ed_lensSemiAxisMajor_1": spot_radius_cm,
        "ed_targetSemiAxisMajor_1": spot_radius_cm,
        "ed_targetSemiAxisMinor_1": spot_radius_cm,
        "ed_adjustBeamsTargetIntensity": ".true.",
        "ed_numberOfBeams": 1,
    }
    for key, value in updates.items():
        text = _set_param(text, key, value)
    if overrides:
        for key, value in overrides.items():
            text = _set_param(text, key, value)
    return text


def build_grid_fn(params: Dict[str, object]):
    import numpy as np
    tmax = float(params.get("tmax", DEFAULT_TMAX))
    dt = min(1.0e-14, tmax / 10.0) if tmax > 0 else 1.0e-14
    t_grid = np.arange(0.0, tmax + dt * 0.5, dt)
    x_grid = np.linspace(XMIN_CM, XMAX_CM, IGRID_SIZE)
    return t_grid, x_grid


class _Scenario(SimulationScenario):
    _REQUIRED = tuple(SIM_INPUT_TEXT)

    def ensure_sim_input(self) -> None:
        d = self.sim_input_dir
        par_name = "vti_cartesian2d_one_2um_ug.par"
        need = [f for f in (*self._REQUIRED, *CN4_TABLES, par_name) if not (d / f).exists()]
        if not need:
            return
        d.mkdir(parents=True, exist_ok=True)
        if not (d / "Config").exists():
            (d / "Config").write_text(build_config(), encoding="utf-8", newline="\n")
        for name, content in SIM_INPUT_TEXT.items():
            if not (d / name).exists():
                (d / name).write_text(content, encoding="utf-8", newline="\n")
        for name in CN4_TABLES:
            dst = d / name
            if dst.exists():
                continue
            src = CN4_ROOT / name
            if not src.is_file():
                raise FileNotFoundError(f"缺少 cn4 表: {src}")
            shutil.copy2(src, dst)
        if not (d / par_name).exists():
            tmax = float(_TMAX_ENV) if _TMAX_ENV else DEFAULT_TMAX
            (d / par_name).write_text(build_par(tmax=tmax), encoding="utf-8", newline="\n")
        bounds = (BOUND1_CM, BOUND2_CM, BOUND3_CM, BOUND4_CM, BOUND5_CM)
        (d / "LAYERS.txt").write_text(
            "\n".join([
                "# VTi_cartesian2d_one_2um_ug 2 µm layer bounds (cm)",
                f"bound1 targetHeight = {bounds[0]:.9e}",
                f"bound2 shld end     = {bounds[1]:.9e}  (V 0.1 um, rho 6.11)",
                f"bound3 samp end     = {bounds[2]:.9e}  (CH 2.0 um, rho 1.0)",
                f"bound4 targ end     = {bounds[3]:.9e}  (Ti 0.1 um, rho 4.54)",
                f"bound5 samp end     = {bounds[4]:.9e}  (CH 50 um, rho 1.0)",
                f"dx dy              = {(XMAX_CM-XMIN_CM)/IGRID_SIZE:.9e} "
                f"{(YMAX_CM-YMIN_CM)/JGRID_SIZE:.9e} cm",
                f"spot area           = {SPOT_AREA_CM2:.15e} cm^2",
                f"peak P3D            = {3.15e14 * SPOT_AREA_CM2:.15e} W",
            ]) + "\n",
            encoding="utf-8", newline="\n")


scenario = _Scenario(
    name="VTi_cartesian2d_one_2um_ug",
    description=(
        "VTiOld2 2D Cartesian UG uniform-grid variant: x=[-300,75]um stack/laser, "
        "y=[-600,600]um spot r=500um, dx=0.02um/dy=1um, no AMR"
    ),
    scenario_dir=_HERE,
    sim_input_dir=_HERE / "sim_input",
    sim_name="vti_cartesian2d_one_2um_ug",
    flash_setup_args=SETUP_ARGS,
    basenm="lasslabug_",
    run_dir_name="runs",
    default_params={"tmax": float(_TMAX_ENV) if _TMAX_ENV else DEFAULT_TMAX},
    build_par=lambda params: build_par(tmax=float(params.get("tmax", DEFAULT_TMAX))),
    build_grid=build_grid_fn,
)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="vti_cartesian2d_one_2um_ug")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_gen = sub.add_parser("gen", help="生成 sim_input")
    p_gen.add_argument("--force", action="store_true")
    p_gen.add_argument("--tmax", default="")
    p_run = sub.add_parser("run", help="运行 FLASH")
    p_run.add_argument("--nproc", type=int, default=UG_NTASKS)
    p_run.add_argument("--tmax", default="")
    p_run.add_argument("--mode", default="wsl")
    p_run.add_argument("--timeout", type=int, default=3600)
    p_val = sub.add_parser("validate", help="静态验证输入")
    p_val.add_argument("--tmax", default="")
    args = ap.parse_args(argv)

    if args.cmd == "gen":
        d = _HERE / "sim_input"
        if args.force:
            shutil.rmtree(d, ignore_errors=True)
        scenario.ensure_sim_input()
        if args.tmax:
            (d / "vti_cartesian2d_one_2um_ug.par").write_text(
                build_par(tmax=float(args.tmax)), encoding="utf-8", newline="\n")
            print(f"[gen] tmax -> {args.tmax}")
        print(f"[gen] 输入就绪: {d}")
        return 0
    if args.cmd == "run":
        params = None
        if args.tmax:
            params = {"tmax": float(args.tmax)}
            (_HERE / "sim_input" / "vti_cartesian2d_one_2um_ug.par").write_text(
                build_par(tmax=float(args.tmax)), encoding="utf-8", newline="\n")
        engine = FlashSimulatorEngine(scenario, mode=args.mode)
        res = engine.run(params_override=params, runs_dir=str(_HERE / "runs"),
                         mpi_nproc=args.nproc, flash_timeout=args.timeout, mode=args.mode)
        print(f"[run] success={res.success} n_chk={res.n_chk} run_dir={res.run_dir}")
        if not res.success:
            print(f"[run] FAIL: {res.error_message}")
            return 1
        return 0
    if args.cmd == "validate":
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "vti_2um_ug_validate", _HERE / "scripts" / "validate_scene.py")
        if spec is None or spec.loader is None:
            print("[validate] 无法加载 scripts/validate_scene.py")
            return 1
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tmax = float(args.tmax) if args.tmax else None
        return 0 if module.validate(_HERE, tmax=tmax) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
