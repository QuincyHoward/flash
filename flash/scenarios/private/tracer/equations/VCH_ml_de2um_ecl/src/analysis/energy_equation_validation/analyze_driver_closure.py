# -*- coding: utf-8 -*-
"""逐 chk、逐 cell 计算直接导出量的能量闭合残差与 PASS 判据。"""
from __future__ import annotations

import csv
from pathlib import Path

import h5py
import numpy as np

from closure_config import DATA, EXPECTED_VARS, ROOT

CHK_DIR = ROOT / "flash_output"
OUT = DATA / "cell_closure.csv"
GROUP_OUT = DATA / "group_closure.csv"
STATUS = DATA / "closure_status.txt"

TOTAL_TERMS = ["cto", "chy", "cra", "cdf", "cso"]
SRC_TERMS = ["cso", "cla", "chx", "cox"]
COMP_TERMS = ["cto", "ceu", "cii", "crr"]
R_VARS = [f"r{i:03d}" for i in range(1, 11)]
Q_VARS = [f"q{i:02d}" for i in range(1, 11)]
S_VARS = [f"s{i:02d}" for i in range(1, 11)]


def list_chk() -> list[Path]:
    root_files = sorted(CHK_DIR.glob("*hdf5_chk_*"))
    if root_files:
        return root_files  # downloaded HPC chk take precedence
    return sorted(CHK_DIR.glob("*/*hdf5_chk_*"))


def read_frame(p: Path) -> dict:
    with h5py.File(p, "r") as f:
        names = [str(n).strip("[]b' ").strip() for n in f["unknown names"][()]]
        leaf = np.asarray(f["node type"]).ravel() == 1
        coords = np.asarray(f["coordinates"])[:, 0][leaf]
        bsize = np.asarray(f["block size"])[:, 0][leaf]
        nx = np.asarray(f["dens"]).shape[-1]
        x = np.concatenate([
            coords[i] + bsize[i] / nx * (np.arange(nx) + 0.5)
            for i in range(len(coords))
        ]) * 1e4  # um
        order = np.argsort(x, kind="stable")
        t = float("nan")
        for r in f["real scalars"][()]:
            nm = r["name"]
            nm = nm.decode().strip() if isinstance(nm, bytes) else str(nm).strip()
            if nm == "time":
                t = float(r["value"])
                break
        out = {"chk": p.name, "t_ns": t * 1e9, "x_um": x[order],
               "ncell": len(x), "present": names}
        for v in EXPECTED_VARS + ["dens", "erad"]:
            if v in names:
                arr = np.asarray(f[v])[leaf].reshape(-1).astype(np.float64)
                out[v] = arr[order]
            else:
                out[v] = None
    return out


def rel_stats(res: np.ndarray, terms: list[np.ndarray]) -> dict:
    scale = np.maximum.reduce([
        np.maximum(np.abs(t), 1e-30) for t in terms
    ] + [np.full_like(res, 1e-30)])
    rel = np.abs(res) / scale
    return {
        "median": float(np.nanmedian(rel)),
        "p95": float(np.nanpercentile(rel, 95)),
        "linf": float(np.nanmax(rel)),
    }


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    files = list_chk()
    if not files:
        OUT.write_text("status,reason\nINTERIM,no chk\n", encoding="utf-8")
        STATUS.write_text("INTERIM: no chk\n", encoding="utf-8")
        print("INTERIM: no chk")
        return 0

    frames = [read_frame(p) for p in files]
    frames.sort(key=lambda f: f["t_ns"])
    first = frames[0]
    rows, grows = [], []
    for fr in frames:
        identity_ok = (fr["ncell"] == first["ncell"] and
                       np.array_equal(fr["x_um"], first["x_um"]))
        arr = {v: fr.get(v) for v in EXPECTED_VARS + ["dens", "erad", "eu0"]}
        if any(arr[v] is None for v in EXPECTED_VARS):
            rows.append({"chk": fr["chk"], "t_ns": fr["t_ns"],
                         "ncell": fr["ncell"], "identity_ok": identity_ok,
                         "total_median": np.nan, "total_linf": np.nan,
                         "src_median": np.nan, "src_linf": np.nan,
                         "comp_median": np.nan, "comp_linf": np.nan,
                         "status": "INTERIM"})
            continue
        res_total = arr["cto"] - sum(arr[v] for v in TOTAL_TERMS[1:])
        res_src = arr["cso"] - sum(arr[v] for v in SRC_TERMS[1:])
        res_comp = arr["cto"] - sum(arr[v] for v in COMP_TERMS[1:])
        st = rel_stats(res_total, [arr[v] for v in TOTAL_TERMS])
        ss = rel_stats(res_src, [arr[v] for v in SRC_TERMS])
        sc = rel_stats(res_comp, [arr[v] for v in COMP_TERMS] + [arr["eu0"]])
        passed = (identity_ok and st["median"] < 1e-4 and st["linf"] < 1e-3
                  and ss["median"] < 1e-4 and ss["linf"] < 1e-3
                  and sc["median"] < 1e-4 and sc["linf"] < 1e-3)
        rows.append({
            "chk": fr["chk"], "t_ns": fr["t_ns"], "ncell": fr["ncell"],
            "identity_ok": identity_ok,
            "total_median": st["median"], "total_p95": st["p95"],
            "total_linf": st["linf"],
            "src_median": ss["median"], "src_p95": ss["p95"],
            "src_linf": ss["linf"],
            "comp_median": sc["median"], "comp_p95": sc["p95"],
            "comp_linf": sc["linf"],
            "status": "PASS" if passed else "INTERIM",
        })
        rsum = sum(arr[v] for v in R_VARS)
        qsum = sum(arr[v] for v in Q_VARS)
        ssum = sum(arr[v] for v in S_VARS)
        erad = arr["erad"] if arr["erad"] is not None else None
        grows.append({
            "chk": fr["chk"], "t_ns": fr["t_ns"],
            "rsum_median": float(np.nanmedian(rsum)),
            "erad_median": float(np.nanmedian(erad)) if erad is not None else np.nan,
            "r_energy_rel_median": float(np.nanmedian(np.abs(rsum - erad) / np.maximum(np.abs(erad), 1e-30))) if erad is not None else np.nan,
            "qsum_median": float(np.nanmedian(qsum)),
            "qsum_abs_linf": float(np.nanmax(np.abs(qsum))),
            "ssum_median": float(np.nanmedian(ssum)),
            "ssum_abs_linf": float(np.nanmax(np.abs(ssum))),
        })

    fieldnames = list(rows[0].keys())
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                        for k, v in r.items()})
    if grows:
        with GROUP_OUT.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(grows[0].keys()))
            w.writeheader()
            for r in grows:
                w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                            for k, v in r.items()})
    overall = "PASS" if all(r.get("status") == "PASS" for r in rows) else "INTERIM"
    STATUS.write_text(f"{overall}: frames={len(rows)}\n", encoding="utf-8")
    print(STATUS.read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
