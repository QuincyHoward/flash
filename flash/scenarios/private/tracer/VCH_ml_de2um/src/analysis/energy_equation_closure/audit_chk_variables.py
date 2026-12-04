# -*- coding: utf-8 -*-
"""审计主算例 chk 中能量闭合变量是否可用。"""
from __future__ import annotations

import csv
from pathlib import Path

import h5py

from closure_config import DATA_DIR, REQUIRED_VARS, RUN_DIR


def main() -> int:
    files = sorted(RUN_DIR.glob("*hdf5_chk_*"))
    if not files:
        print("未找到 chk")
        return 2
    avail = set()
    with h5py.File(files[0], "r") as f:
        for n in f["unknown names"][()]:
            s = str(n)
            avail.add(s.strip("[]b' ").strip())
    rows = []
    for v in REQUIRED_VARS:
        rows.append({"variable": v, "present": "yes" if v in avail else "no"})
    missing = [r["variable"] for r in rows if r["present"] == "no"]
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = DATA_DIR / "variable_audit.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["variable", "present"])
        w.writeheader()
        w.writerows(rows)
    (DATA_DIR / "variable_audit.txt").write_text(
        f"chk sample: {files[0]}\n"
        f"present: {len(REQUIRED_VARS) - len(missing)}/{len(REQUIRED_VARS)}\n"
        f"missing: {missing}\n", encoding="utf-8")
    print(f"变量审计 → {out}; missing={missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
