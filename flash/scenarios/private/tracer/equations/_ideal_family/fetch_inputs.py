from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path

from flash.flash_run.remote.remote_deploy import FlashRemoteDeploy

PATTERNS = [
    "flash.par",
    "Config",
    "Makefile",
    "LAYERS.txt",
    "run_flash.sh",
    "submit_flash.sh",
    "Simulation_*.F90",
    "Grid_*.F90",
    "Driver_*.F90",
    "RadTrans.F90",
    "IO_output*.F90",
    "patch_flash_maps.py",
    "io_h5create_dataset.c",
    "*.cn4",
    "VTiIdeal2_out.txt",
    "VTiIdeal2_err.txt",
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Download exact HPC input snapshot for an ideal-family run")
    ap.add_argument("--remote-dir", required=True)
    ap.add_argument("--local-dir", required=True)
    ap.add_argument("--credential", default="flash_ssh")
    args = ap.parse_args()

    local = Path(args.local_dir)
    local.mkdir(parents=True, exist_ok=True)
    with FlashRemoteDeploy(credential_name=args.credential) as d:
        stdout, stderr, rc = d.execute(f"ls -1 {args.remote_dir} 2>/dev/null")
        if rc != 0:
            print(stderr)
            return rc
        names = [line.strip() for line in stdout.splitlines() if line.strip()]
        selected = [n for n in names if any(fnmatch.fnmatch(n, p) for p in PATTERNS)]
        for name in selected:
            d.download(f"{args.remote_dir}/{name}", str(local / name))
            print(f"[OK] {name}")
    print(f"[OK] downloaded {len(selected)} files -> {local}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
