"""vti_cartesian2d_one — VTiOld2 的二维笛卡尔派生场景（2 µm CH）。

几何：x 为激光/层堆叠方向，范围 [-300, 75] µm；y 为横向，范围 [-600, 600] µm。
材料层沿 x 铺叠并在 y 方向铺满；激光沿 +x 正入射，平顶光斑半径 500 µm。
功率：保持 VTiOld2 的 82 点 1D 强度曲线，按 A=π(0.05 cm)^2 换成 3D 等效功率。
"""
from __future__ import annotations

import argparse
import math
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_HERE = Path(__file__).resolve().parent
_REPO = _HERE
for _ in range(12):
    if (_REPO / "pyproject.toml").is_file():
        break
    _REPO = _REPO.parent
else:
    raise RuntimeError("vti_cartesian2d_one: 无法定位仓库根 (需 pyproject.toml)")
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
LENS_X_CM = -0.05                         # 入射面放在上游域外，避免 lens inside domain 检查
TARGET_X_CM = 0.0

DEFAULT_TMAX = 1.6e-9
CHECKPOINT_INTERVAL_S = 1.0e-11                  # 10 ps
ENV_TMAX_NAME = "VTI_CART2D_ONE_TMAX"
_TMAX_ENV = os.environ.get(ENV_TMAX_NAME, "").strip()

NBLOCKX, NBLOCKY = 10, 16
NXB, NYB = 32, 16
LREFINE_MAX, LREFINE_MIN = 7, 1
MAXBLOCKS = 4096                          # 每进程块上限；48 进程时避免按 32768/进程爆内存

# 2 µm CH 的 1D 层边界（cm）；V/Ti 厚度均 1.0e-5 cm
BOUND1_CM = 0.0
BOUND2_CM = 1.0e-5
BOUND3_CM = 2.1e-4
BOUND4_CM = 2.2e-4
BOUND5_CM = 5.22e-3

SETUP_ARGS = (
    "-2d +cartesian -nxb=32 -nyb=16 -maxblocks=4096 +hdf5typeio "
    "species=cham,targ,shld,samp +mtmmmt +laser +uhd3t +mgd "
    "mgd_meshgroups=10 ed_maxBeams=1 ed_maxPulseSections=300"
)

SCENE_SPEC = {
    "geometry": "cartesian",
    "axis": "x=laser/stack, y=transverse",
    "domain_x_um": [-300.0, 75.0],
    "domain_y_um": [-600.0, 600.0],
    "spot_radius_um": 500.0,
    "beam_count": 1,
    "incidence_deg": 0.0,
    "power_unit": "W (3D equivalent, converted by FLASH to W/cm)",
    "spot_area_cm2": SPOT_AREA_CM2,
}

# ── FLASH 源输入 ──────────────────────────────────────────────────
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
  real, save :: sim_refineYCoreCm, sim_refineYMidCm, sim_refineSampNearCm
  real, save :: sim_refineSpeciesThreshold
  integer, save :: sim_refineHi, sim_refineMid, sim_refineLo
  integer, save :: sim_refineSeedPasses
  real, save :: sim_refineSeedXEndCm, sim_refineSeedYMaxCm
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
  call RuntimeParameters_get('sim_refineYCoreCm', sim_refineYCoreCm)
  call RuntimeParameters_get('sim_refineYMidCm', sim_refineYMidCm)
  call RuntimeParameters_get('sim_refineSampNearCm', sim_refineSampNearCm)
  call RuntimeParameters_get('sim_refineSpeciesThreshold', sim_refineSpeciesThreshold)
  call RuntimeParameters_get('sim_refineHi', sim_refineHi)
  call RuntimeParameters_get('sim_refineMid', sim_refineMid)
  call RuntimeParameters_get('sim_refineLo', sim_refineLo)
  call RuntimeParameters_get('sim_refineSeedPasses', sim_refineSeedPasses)
  call RuntimeParameters_get('sim_refineSeedXEndCm', sim_refineSeedXEndCm)
  call RuntimeParameters_get('sim_refineSeedYMaxCm', sim_refineSeedYMaxCm)
end subroutine Simulation_init
''',
    "Simulation_initBlock.F90": r'''!! 2D Cartesian VTi: x is stack/laser axis, y is transverse and fully filled.
!! Sub-cell overlap initialization keeps 0.1 um V/Ti layers visible on coarse AMR.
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

  ! 6 axial intervals: upstream He / V / CH / Ti / CH / downstream He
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
    "Grid_markRefineDerefine.F90": r'''!! Custom AMR: species-driven x ranking + y bands + dens/tele gradient assist.
subroutine Grid_markRefineDerefine()
  use Grid_data, ONLY : gr_refine_cutoff, gr_derefine_cutoff, gr_refine_filter, &
       gr_numRefineVars, gr_refine_var, gr_eosModeNow
  use tree, ONLY : newchild, refine, derefine, stay, nodetype, lrefine
  use Logfile_interface, ONLY : Logfile_stampVarMask
  use Grid_interface, ONLY : Grid_fillGuardCells, Grid_getListOfBlocks, &
       Grid_getBlkIndexLimits, Grid_getBlkBoundBox, Grid_getBlkPtr, &
       Grid_releaseBlkPtr, Grid_getCellCoords
  use Simulation_data, ONLY : sim_targetHeight, sim_shldRadius, sim_sampRadius, &
       sim_targetRadius, sim_sampHeight, sim_refineYCoreCm, sim_refineYMidCm, &
       sim_refineSampNearCm, sim_refineSpeciesThreshold, sim_refineHi, &
       sim_refineMid, sim_refineLo, sim_refineSeedPasses, &
       sim_refineSeedXEndCm, sim_refineSeedYMaxCm
  implicit none
#include "constants.h"
#include "Flash.h"
  integer, parameter :: maskSize = NUNK_VARS + NDIM * NFACE_VARS
  logical :: gcMask(maskSize)
  logical, save :: gcMaskArgsLogged = .FALSE.
  integer, save :: eosModeLast = 0
  integer, save :: seedPass = 0
  real :: ref_cut, deref_cut, ref_filter
  integer :: l, i, lb, blockCount
  integer, dimension(MAXBLOCKS) :: blkList
  real, dimension(LOW:HIGH, MDIM) :: boundBox
  integer :: blkLimits(2, MDIM), blkLimitsGC(2, MDIM)
  real, allocatable :: xcent(:)
  real, pointer, dimension(:,:,:,:) :: unk
  real :: ay, dmin, xc, sampEndCm
  real :: hasThr
  integer :: xrank, yrank, prio, target
  integer :: xlo, nxg
  logical :: hasST, hasSamp, seedHit
#ifndef CHAM_SPEC
  integer :: CHAM_SPEC = 1, TARG_SPEC = 2, SHLD_SPEC = 3, SAMP_SPEC = 4
#endif

  newchild(:) = .FALSE.
  refine(:)   = .FALSE.
  derefine(:) = .FALSE.
  stay(:)     = .FALSE.

  if (gr_eosModeNow .NE. eosModeLast) then
     gcMaskArgsLogged = .FALSE.
     eosModeLast = gr_eosModeNow
  end if

  gcMask = .FALSE.
  do l = 1, gr_numRefineVars
     if (gr_refine_var(l) > 0) gcMask(gr_refine_var(l)) = .TRUE.
  end do
#if NSPECIES > 0
  gcMask(SHLD_SPEC) = .TRUE.
  gcMask(SAMP_SPEC) = .TRUE.
  gcMask(TARG_SPEC) = .TRUE.
#endif
  gcMask(NUNK_VARS+1:min(maskSize, NUNK_VARS+NDIM*NFACE_VARS)) = .TRUE.
  call Grid_fillGuardCells(CENTER_FACES, ALLDIR, doEos=.TRUE., &
       maskSize=maskSize, mask=gcMask, makeMaskConsistent=.TRUE., &
       doLogMask=.NOT.gcMaskArgsLogged, selectBlockType=ACTIVE_BLKS)
  gcMaskArgsLogged = .TRUE.

  do l = 1, gr_numRefineVars
     ref_cut = gr_refine_cutoff(l)
     deref_cut = gr_derefine_cutoff(l)
     ref_filter = gr_refine_filter(l)
     call gr_markRefineDerefine(gr_refine_var(l), ref_cut, deref_cut, ref_filter)
  end do

  hasThr = sim_refineSpeciesThreshold
  sampEndCm = sim_targetHeight + sim_shldRadius + sim_sampRadius &
              + sim_targetRadius + sim_sampHeight

  call Grid_getListOfBlocks(ACTIVE_BLKS, blkList, blockCount)
  do i = 1, blockCount
     lb = blkList(i)
     if (nodetype(lb) /= LEAF) cycle
     call Grid_getBlkIndexLimits(lb, blkLimits, blkLimitsGC)
     call Grid_getBlkBoundBox(lb, boundBox)
     call Grid_getBlkPtr(lb, unk, CENTER)
     xlo = blkLimitsGC(LOW, IAXIS)
     nxg = blkLimitsGC(HIGH, IAXIS) - xlo + 1
     allocate(xcent(nxg))
     call Grid_getCellCoords(IAXIS, lb, CENTER, .TRUE., xcent, nxg)

     hasST = .FALSE.
     hasSamp = .FALSE.
#if NSPECIES > 0
     hasST = any(unk(SHLD_SPEC, &
          blkLimits(LOW,IAXIS):blkLimits(HIGH,IAXIS), &
          blkLimits(LOW,JAXIS):blkLimits(HIGH,JAXIS), &
          blkLimits(LOW,KAXIS):blkLimits(HIGH,KAXIS)) > hasThr) .or. &
          any(unk(TARG_SPEC, &
          blkLimits(LOW,IAXIS):blkLimits(HIGH,IAXIS), &
          blkLimits(LOW,JAXIS):blkLimits(HIGH,JAXIS), &
          blkLimits(LOW,KAXIS):blkLimits(HIGH,KAXIS)) > hasThr)
     hasSamp = any(unk(SAMP_SPEC, &
          blkLimits(LOW,IAXIS):blkLimits(HIGH,IAXIS), &
          blkLimits(LOW,JAXIS):blkLimits(HIGH,JAXIS), &
          blkLimits(LOW,KAXIS):blkLimits(HIGH,KAXIS)) > hasThr)
#endif
     if (hasST) then
        xrank = 1
     else if (hasSamp) then
        dmin = huge(1.0)
        call samp_distance_rank(lb, unk, xcent, xlo, hasThr, dmin)
        if (dmin <= sim_refineSampNearCm) then
           xrank = 2
        else
           xrank = 3
        end if
     else
        xrank = 3
     end if

     ay = abs(0.5 * (boundBox(LOW, JAXIS) + boundBox(HIGH, JAXIS)))
     if (ay <= sim_refineYCoreCm) then
        yrank = 1
     else if (ay <= sim_refineYMidCm) then
        yrank = 2
     else
        yrank = 3
     end if

     seedHit = .FALSE.
     if (seedPass < sim_refineSeedPasses) then
        if (boundBox(HIGH, IAXIS) >= 0.0 .and. &
            boundBox(LOW, IAXIS) <= sim_refineSeedXEndCm .and. &
            ay <= sim_refineSeedYMaxCm) seedHit = .TRUE.
     end if
     if (seedHit) then
        prio = 1
     else
        prio = max(xrank, yrank)
     end if
     target = targetLevel(prio)

     if (lrefine(lb) < target) then
        refine(lb) = .TRUE.
        derefine(lb) = .FALSE.
     else if (lrefine(lb) > target) then
        refine(lb) = .FALSE.
        derefine(lb) = .TRUE.
     else
        refine(lb) = .FALSE.
        derefine(lb) = .FALSE.
     end if

     deallocate(xcent)
     call Grid_releaseBlkPtr(lb, unk, CENTER)
  end do

  where (nodetype(:) .NE. LEAF)
     refine(:) = .FALSE.
     derefine(:) = .FALSE.
  end where
  seedPass = seedPass + 1

contains

  integer function targetLevel(p)
    integer, intent(in) :: p
    if (p <= 1) then
       targetLevel = sim_refineHi
    else if (p == 2) then
       targetLevel = sim_refineMid
    else
       targetLevel = sim_refineLo
    end if
  end function targetLevel

  subroutine samp_distance_rank(lb_, unk_, xcent_, xlo_, thr_, dmin_)
    integer, intent(in) :: lb_
    real, pointer, dimension(:,:,:,:), intent(in) :: unk_
    real, dimension(:), intent(in) :: xcent_
    integer, intent(in) :: xlo_
    real, intent(in) :: thr_
    real, intent(inout) :: dmin_
    integer :: ii, jj, kk, i0, j0, k0, i1, j1, k1
    integer :: lims(2, MDIM), limsGC(2, MDIM)
    call Grid_getBlkIndexLimits(lb_, lims, limsGC)
    do k0 = lims(LOW, KAXIS), lims(HIGH, KAXIS)
       do j0 = lims(LOW, JAXIS), lims(HIGH, JAXIS)
          do i0 = lims(LOW, IAXIS), lims(HIGH, IAXIS)
             if (unk_(SAMP_SPEC, i0, j0, k0) <= thr_) cycle
             do kk = limsGC(LOW, KAXIS), limsGC(HIGH, KAXIS)
                do jj = limsGC(LOW, JAXIS), limsGC(HIGH, JAXIS)
                   do ii = limsGC(LOW, IAXIS), limsGC(HIGH, IAXIS)
                      if (unk_(SHLD_SPEC, ii, jj, kk) > thr_ .or. &
                          unk_(TARG_SPEC, ii, jj, kk) > thr_) then
                         dmin_ = min(dmin_, abs(xcent_(i0 - xlo_ + 1) &
                              - xcent_(ii - xlo_ + 1)))
                      end if
                   end do
                end do
             end do
          end do
       end do
    end do
  end subroutine samp_distance_rank

end subroutine Grid_markRefineDerefine
''',
}

EXTRA_CONFIG_PARAMS: Tuple[Tuple[str, str, object], ...] = (
    ("sim_refineYCoreCm", "REAL", 0.03),
    ("sim_refineYMidCm", "REAL", 0.05),
    ("sim_refineSampNearCm", "REAL", 5.0e-4),
    ("sim_refineSpeciesThreshold", "REAL", 0.1),
    ("sim_refineHi", "INTEGER", 7),
    ("sim_refineMid", "INTEGER", 5),
    ("sim_refineLo", "INTEGER", 3),
    ("sim_refineSeedPasses", "INTEGER", 6),
    ("sim_refineSeedXEndCm", "REAL", 2.5e-4),
    ("sim_refineSeedYMaxCm", "REAL", 1.0e-2),
)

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
    for name, typ, value in EXTRA_CONFIG_PARAMS:
        lines.append(f"PARAMETER {name} {typ} {_fmt(value)}")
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
    """从 VTiOld2 par 定点改写为二维笛卡尔 par；82 点脉冲按光斑面积缩放。"""
    text = OLD_PAR.read_text(encoding="utf-8")
    pulse = load_scaled_pulse(text, spot_radius_cm)
    for idx, power in pulse.items():
        text = _set_param(text, f"ed_power_1_{idx}", power)

    updates: Dict[str, object] = {
        "run_comment": '"VTi_cartesian2d_one 2D cartesian, x-stack, y-spot r=500um"',
        "xmin": XMIN_CM, "xmax": XMAX_CM, "ymin": YMIN_CM, "ymax": YMAX_CM,
        "nblockx": NBLOCKX, "nblocky": NBLOCKY,
        "lrefine_max": LREFINE_MAX, "lrefine_min": LREFINE_MIN,
        "tmax": tmax, "dtinit": 1.0e-16, "dtmin": 1.0e-16, "dtmax": 1.6e-9,
        "cfl": 0.1,
        "RiemannSolver": '"LLF"',
        "use_hybridOrder": ".false.",
        "checkpointFileIntervalTime": CHECKPOINT_INTERVAL_S,
        "checkpointFileIntervalStep": 2000000000,
        "plotFileIntervalTime": 1.0e100,
        "plotFileIntervalStep": 2000000000,
        "ignoreForcedPlot": ".true.",
        "geometry": '"cartesian"',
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
        "sim_refineYCoreCm": 0.03,
        "sim_refineYMidCm": 0.05,
        "sim_refineSampNearCm": 5.0e-4,
        "sim_refineSpeciesThreshold": 0.1,
        "sim_refineHi": LREFINE_MAX,
        "sim_refineMid": 5,
        "sim_refineLo": 3,
        "sim_refineSeedPasses": 6,
        "sim_refineSeedXEndCm": 2.5e-4,
        "sim_refineSeedYMaxCm": 1.0e-2,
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
    x_grid = np.linspace(XMIN_CM, XMAX_CM, 128)
    return t_grid, x_grid


class _Scenario(SimulationScenario):
    _REQUIRED = ("Config", "Makefile", *(k for k in SIM_INPUT_TEXT if k != "Makefile"))

    def ensure_sim_input(self) -> None:
        d = self.sim_input_dir
        par_name = "vti_cartesian2d_one.par"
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
                "# VTi_cartesian2d_one 2 µm layer bounds (cm)",
                f"bound1 targetHeight = {bounds[0]:.9e}",
                f"bound2 shld end     = {bounds[1]:.9e}  (V 0.1 um, rho 6.11)",
                f"bound3 samp end     = {bounds[2]:.9e}  (CH 2.0 um, rho 1.0)",
                f"bound4 targ end     = {bounds[3]:.9e}  (Ti 0.1 um, rho 4.54)",
                f"bound5 samp end     = {bounds[4]:.9e}  (CH 50 um, rho 1.0)",
                f"spot area           = {SPOT_AREA_CM2:.15e} cm^2",
                f"peak P3D            = {3.15e14 * SPOT_AREA_CM2:.15e} W",
            ]) + "\n",
            encoding="utf-8", newline="\n")


scenario = _Scenario(
    name="VTi_cartesian2d_one",
    description=(
        "VTiOld2 二维笛卡尔派生: x=[-300,75]um 激光/层堆叠, y=[-600,600]um 平顶光斑 "
        "r=500um, 单束正入射, 82 点强度按光斑面积换成功率"
    ),
    scenario_dir=_HERE,
    sim_input_dir=_HERE / "sim_input",
    sim_name="vti_cartesian2d_one",
    flash_setup_args=SETUP_ARGS,
    basenm="lasslab_",
    run_dir_name="runs",
    default_params={"tmax": float(_TMAX_ENV) if _TMAX_ENV else DEFAULT_TMAX},
    build_par=lambda params: build_par(tmax=float(params.get("tmax", DEFAULT_TMAX))),
    build_grid=build_grid_fn,
)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="vti_cartesian2d_one")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_gen = sub.add_parser("gen", help="生成 sim_input")
    p_gen.add_argument("--force", action="store_true")
    p_gen.add_argument("--tmax", default="")
    p_run = sub.add_parser("run", help="运行 FLASH")
    p_run.add_argument("--nproc", type=int, default=48)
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
            (d / "vti_cartesian2d_one.par").write_text(
                build_par(tmax=float(args.tmax)), encoding="utf-8", newline="\n")
            print(f"[gen] tmax -> {args.tmax}")
        print(f"[gen] 输入就绪: {d}")
        return 0
    if args.cmd == "run":
        params = None
        if args.tmax:
            params = {"tmax": float(args.tmax)}
            (_HERE / "sim_input" / "vti_cartesian2d_one.par").write_text(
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
            "vti_validate_scene", _HERE / "scripts" / "validate_scene.py")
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
