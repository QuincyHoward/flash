"""VTiOld1 — ReDo042sp_CH042sp1um8.00e-02 的 exact-clone 场景脚本。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE
while ROOT != ROOT.parent and not (ROOT / "pyproject.toml").exists():
    ROOT = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import exact_analysis  # noqa: E402
import exact_builder  # noqa: E402

SCENE_NAME = "VTiOld1"
DEPTH_UM = 1


def main() -> bool:
    ap = argparse.ArgumentParser(description=f"{SCENE_NAME} exact clone")
    ap.add_argument("--gen-only", action="store_true", help="只生成输入，不运行 WSL")
    args = ap.parse_args()

    exact_builder.generate_inputs(DEPTH_UM)
    if args.gen_only:
        return True

    from flash.scenarios.core.runner import WslSpec, run_wsl, user_flash_home

    spec = WslSpec(
        input_dir=exact_builder.input_dir(DEPTH_UM),
        output_dir=exact_builder.output_dir(DEPTH_UM),
        plots_dir=exact_builder.plots_dir(DEPTH_UM),
        objdir=f"{exact_builder._sim_user_dir()}/LaserSlab_{SCENE_NAME}",
        analyze_local=exact_analysis.analyze_local_all,
        flash_home=user_flash_home(),
        wsl_timeout=24 * 3600,
        outputfiles_dir=exact_builder.output_dir(DEPTH_UM) / "outputfiles",
    )
    return run_wsl(spec, {"dimension": 1, "tmax": 1.6e-9})


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
