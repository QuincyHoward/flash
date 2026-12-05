from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

_ROOT = Path(__file__).resolve()
for _ in range(14):
    if (_ROOT / "pyproject.toml").exists():
        sys.path.insert(0, str(_ROOT))
        break
    _ROOT = _ROOT.parent

from flash.scenarios.core.runner import get_sim_user_dir
from flash.scenarios.private.tracer.equations._ideal_family.builder import audit_inputs, build_inputs
from flash.scenarios.private.tracer.equations._ideal_family.runner import run_hpc, scene_paths
from flash.scenarios.private.tracer.equations._ideal_family.validation import write_validation_report
from .spec import SMOKE, VTI_IDEAL_2


def main() -> int:
    ap = argparse.ArgumentParser(description="VTiIdeal2: ideal-gas EOS + tabulated opacity + full radiation output")
    ap.add_argument("action", nargs="?", default="all",
                    help="hpc staged action: all/upload/submit/monitor/download/status")
    ap.add_argument("--gen-only", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--user-dir", default=None)
    ap.add_argument("--wait", type=int, default=None)
    ap.add_argument("--tmax", type=float, default=None, help="override tmax in seconds")
    args = ap.parse_args()

    spec = SMOKE if args.smoke else VTI_IDEAL_2
    if args.tmax is not None:
        spec = replace(spec, tmax=args.tmax)
    user_dir = args.user_dir or get_sim_user_dir()
    input_dir = build_inputs(spec, user_dir=user_dir)
    audit = audit_inputs(spec, input_dir)
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    if not all([audit["all_eos_gam"], audit["mgd_groups"], audit["script_lf"], not audit["missing_variables"]]):
        print("Input audit failed", file=sys.stderr)
        return 1
    if args.gen_only:
        return 0

    ok = run_hpc(spec, action=args.action, wait_seconds=args.wait)
    if ok and args.action in ("all", "download"):
        report = write_validation_report(spec)
        print(f"validation report: {report}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
