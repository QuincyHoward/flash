from __future__ import annotations

from pathlib import Path

from flash.scenarios.core.runner import HpcRunner, HpcSpec, get_sim_user_dir, user_flash_home

from .spec import SceneSpec

EQUATIONS_ROOT = Path(__file__).resolve().parents[1]


def scene_paths(spec: SceneSpec) -> dict[str, Path]:
    root = EQUATIONS_ROOT / spec.scene_name
    return {
        "root": root,
        "input": root / "flash_input" / spec.input_subdir,
        "output": root / "flash_output",
        "plots": root / "plots",
    }


def make_hpc_spec(spec: SceneSpec) -> HpcSpec:
    paths = scene_paths(spec)
    user_dir = get_sim_user_dir()
    for key in ("output", "plots"):
        paths[key].mkdir(parents=True, exist_ok=True)
    return HpcSpec(
        name=spec.input_subdir,
        input_dir=paths["input"],
        output_dir=paths["output"],
        plots_dir=paths["plots"],
        objdir=f"{user_dir}/{spec.sim_name}",
        flash_home=user_flash_home(),
        work_base=f"{user_flash_home()}/AI/Aitemp",
        remote_analysis_script="",
        remote_analysis_cmd="true",
        frames=0,
        with_plt=False,
    )


def run_hpc(spec: SceneSpec, action: str = "all", tmax: float | None = None,
            wait_seconds: int | None = None) -> bool:
    runner = HpcRunner(make_hpc_spec(spec))
    cfg = {"dimension": 1, "tmax": spec.tmax if tmax is None else tmax}
    if action == "all":
        return runner.all(cfg)
    return runner.staged(action, wait_seconds=wait_seconds)
