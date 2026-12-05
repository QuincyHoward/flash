from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from flash.scenarios.private.tracer.equations._ideal_family.materials import VTI_MATERIALS
from flash.scenarios.private.tracer.equations._ideal_family.spec import SceneSpec

SCENES_ROOT = Path(__file__).resolve().parents[1]
SOURCE_INPUT = (
    SCENES_ROOT.parent / "VTi_oldstyle" / "flash_input" / "VTiOld2" / "run_000001"
)

VTI_IDEAL_2 = SceneSpec(
    scene_name="VTi_ideal",
    sim_name="LaserSlab_VTiIdeal2",
    input_subdir="VTiIdeal2",
    par_name="flash.par",
    source_input_dir=SOURCE_INPUT,
    species=("cham", "targ", "shld", "samp"),
    materials=VTI_MATERIALS,
    depth_um=2.0,
    tmax=4.0e-10,
    smoke_tmax=1.0e-11,
    checkpoint_interval_time=1.0e-11,
    smoke_checkpoint_interval_time=1.0e-12,
)

SMOKE = replace(
    VTI_IDEAL_2,
    tmax=VTI_IDEAL_2.smoke_tmax,
    checkpoint_interval_time=VTI_IDEAL_2.smoke_checkpoint_interval_time,
)
