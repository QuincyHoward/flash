# -*- coding: utf-8 -*-
"""Generate concise multigroup radiation consistency summary."""
from __future__ import annotations

import csv
from pathlib import Path

from closure_config import DATA

SRC = DATA / "group_closure.csv"
OUT = DATA / "group_radiation_summary.txt"


def main() -> int:
    if not SRC.exists():
        OUT.write_text("INTERIM: group_closure.csv missing\n", encoding="utf-8")
        return 0
    with SRC.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        OUT.write_text("INTERIM: no group rows\n", encoding="utf-8")
        return 0
    vals = [float(r["r_energy_rel_median"]) for r in rows]
    OUT.write_text(
        "Multigroup radiation energy consistency\n"
        f"frames: {len(rows)}\n"
        f"sum(r001..r010) vs erad relative median max: {max(vals):.6e}\n"
        "PASS threshold: 1e-4\n",
        encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
