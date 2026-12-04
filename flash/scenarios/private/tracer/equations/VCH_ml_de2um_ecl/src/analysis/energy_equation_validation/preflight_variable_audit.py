# -*- coding: utf-8 -*-
"""Preflight audit of direct-export variable names before FLASH setup."""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENE = HERE.parents[2]
sys.path.insert(0, str(HERE))
from closure_config import EXPECTED_VARS  # noqa: E402

CONFIG = SCENE / "flash_input" / "Config"
# r001..r010 are produced natively by MGD; declaring them in Config duplicates
# HDF5 dataset names. Preflight only checks user-added Config variables here.
CONFIG_EXPECTED = [v for v in EXPECTED_VARS if not (v.startswith("r") and v[1:].isdigit())]


def main() -> int:
    text = CONFIG.read_text(encoding="utf-8", errors="replace")
    declared = re.findall(r"^\s*VARIABLE\s+(\S+)\s+TYPE:", text, re.M)
    problems = []
    overlong = [v for v in declared if len(v) > 4]
    if overlong:
        problems.append(f"overlong variables: {overlong}")
    missing = [v for v in CONFIG_EXPECTED if v not in declared]
    if missing:
        problems.append(f"missing expected variables: {missing}")
    trunc = Counter(v[:4] for v in declared)
    dup4 = {k: v for k, v in trunc.items() if v > 1}
    if dup4:
        problems.append(f"4-char truncated duplicates: {dup4}")
    print(f"[preflight] Config={CONFIG}")
    print(f"[preflight] declared={len(declared)} expected={len(EXPECTED_VARS)}")
    if problems:
        for p in problems:
            print("[preflight] FAIL", p)
        return 2
    print("[preflight] PASS: all variables <=4 chars, present, unique after truncation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
