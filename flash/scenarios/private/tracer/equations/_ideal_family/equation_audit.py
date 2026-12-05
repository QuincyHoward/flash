from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from flash.output_pro.hdf5pro.flash_hdf5 import FlashHDF5File

from .runner import scene_paths
from .spec import SceneSpec


def _flat(f: FlashHDF5File, name: str) -> np.ndarray:
    return np.asarray(f.read_var(name), dtype=np.float64).reshape(-1)


def _x_and_dx(f: FlashHDF5File, nxb: int):
    bbox = np.asarray(f.read_dataset("bounding box"), dtype=np.float64)
    width = bbox[:, 0, 1] - bbox[:, 0, 0]
    dx = width / nxb
    x = bbox[:, 0, 0][:, None] + dx[:, None] * (np.arange(nxb) + 0.5)
    return x.reshape(-1), np.repeat(dx, nxb)


def _stats(a: np.ndarray) -> dict:
    a = np.asarray(a, dtype=np.float64)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"n": 0, "median_abs": None, "linf": None}
    return {"n": int(a.size), "median_abs": float(np.median(np.abs(a))), "linf": float(np.max(np.abs(a)))}


def audit_equations(spec: SceneSpec) -> dict:
    out = scene_paths(spec)["output"]
    files = sorted(p for p in out.rglob("*chk*") if p.is_file() and p.suffix not in {".json", ".log"})
    if not files:
        return {"status": "INTERIM", "reason": "no chk files"}

    eos_res = {"pele": [], "pion": [], "prad": [], "pres": []}
    group_res = []
    closure = {"R_tot": [], "R_src": [], "R_comp": []}
    radiation_eq: dict[str, list[float]] = {}
    times = []
    frames = []

    with FlashHDF5File(str(files[0])) as f:
        nxb = int(f.integer_scalars.get("nxb", 16))
        names = set(f.varnames)

    for path in files:
        with FlashHDF5File(str(path)) as f:
            names = set(f.varnames)
            x, dx = _x_and_dx(f, nxb)
            order = np.argsort(x)
            xs = x[order]
            rho = _flat(f, "dens")[order]
            t = float(f.real_scalars.get("time", 0.0))
            times.append(t)

            if all(v in names for v in ("pele", "eele", "pion", "eion", "prad", "erad", "pres", "dens")):
                pele, pion, prad, pres = (_flat(f, v)[order] for v in ("pele", "pion", "prad", "pres"))
                eele, eion, erad = (_flat(f, v)[order] for v in ("eele", "eion", "erad"))
                gm = 5.0 / 3.0
                eos_res["pele"].append(_stats(pele / np.maximum(rho * eele, 1e-300) - (gm - 1)))
                eos_res["pion"].append(_stats(pion / np.maximum(rho * eion, 1e-300) - (gm - 1)))
                eos_res["prad"].append(_stats(
                    (prad - rho * erad / 3.0) / np.maximum(np.abs(prad), 1e-300)
                ))
                eos_res["pres"].append(_stats(
                    (pres - (pele + pion + prad)) / np.maximum(np.abs(pres), 1e-300)
                ))

            rnames = [f"r{g:03d}" for g in range(1, spec.mgd_groups + 1)]
            if all(v in names for v in rnames) and "erad" in names:
                rs = np.sum(np.column_stack([_flat(f, v)[order] for v in rnames]), axis=1)
                er = _flat(f, "erad")[order]
                group_res.append(_stats(np.abs(rs - er) / np.maximum(np.abs(er), 1e-300)))

            if all(v in names for v in ("cto", "chy", "cra", "cdf", "cso", "cla", "chx", "cox", "ceu", "cii", "crr")):
                cto, chy, cra, cdf, cso = (_flat(f, v)[order] for v in ("cto", "chy", "cra", "cdf", "cso"))
                cla, chx, cox = (_flat(f, v)[order] for v in ("cla", "chx", "cox"))
                ceu, cii, crr = (_flat(f, v)[order] for v in ("ceu", "cii", "crr"))
                closure["R_tot"].append(_stats(cto - (chy + cra + cdf + cso)))
                closure["R_src"].append(_stats(cso - (cla + chx + cox)))
                closure["R_comp"].append(_stats(cto - (ceu + cii + crr)))

            frames.append({
                "time": t,
                "x": xs,
                "dx": dx[order],
                "rho": rho,
                "velx": _flat(f, "velx")[order] if "velx" in names else None,
                "prad": _flat(f, "prad")[order] if "prad" in names else None,
                "pres": _flat(f, "pres")[order] if "pres" in names else None,
            })

    def worst(key: str) -> dict:
        vals = eos_res[key]
        if not vals:
            return {"n": 0, "median_abs": None, "linf": None}
        finite = [v for v in vals if v["linf"] is not None]
        return {
            "n": len(finite),
            "median_abs": float(np.median([v["median_abs"] for v in finite])),
            "linf": float(max(v["linf"] for v in finite)),
        }

    report = {
        "scene": spec.scene_name,
        "n_frames": len(files),
        "time_first": times[0],
        "time_last": times[-1],
        "EOS_closure": {k: worst(k) for k in eos_res},
        "group_energy_closure": {
            "n": len(group_res),
            "median_abs": float(np.median([v["median_abs"] for v in group_res])) if group_res else None,
            "linf": float(max(v["linf"] for v in group_res)) if group_res else None,
        },
        "instrumented_energy_closure": {
            k: {"n": len(v), "median_abs": float(np.median([x["median_abs"] for x in v])),
                "linf": float(max(x["linf"] for x in v))}
            if v else {"n": 0, "median_abs": None, "linf": None}
            for k, v in closure.items()
        },
    }

    if len(frames) >= 2 and frames[0]["velx"] is not None:
        acc_correlations = []
        accel_scales = []
        for a, b in zip(frames[:-1], frames[1:]):
            dt = b["time"] - a["time"]
            if dt <= 0:
                continue
            if not np.array_equal(a["x"], b["x"]):
                continue
            v_date = (b["velx"] - a["velx"]) / dt
            if b["pres"] is not None:
                dp = np.gradient(b["pres"], b["x"])
                p_acc = -dp / np.maximum(b["rho"], 1e-300)
                m = np.isfinite(v_date) & np.isfinite(p_acc)
                if np.count_nonzero(m) > 10 and np.std(v_date[m]) > 0 and np.std(p_acc[m]) > 0:
                    acc_correlations.append(float(np.corrcoef(v_date[m], p_acc[m])[0, 1]))
            accel_scales.append(_stats(v_date))
        report["momentum_diagnostic"] = {
            "n_pairs": len(accel_scales),
            "velocity_derivative_linf": max((v["linf"] for v in accel_scales if v["linf"] is not None), default=None),
            "pressure_gradient_accel_correlation_median": float(np.median(acc_correlations)) if acc_correlations else None,
        }

    report["status"] = "PASS" if report["EOS_closure"]["pres"]["linf"] < 1e-8 else "INTERIM"
    return report


def write_equation_audit(spec: SceneSpec) -> Path:
    report = audit_equations(spec)
    out = scene_paths(spec)["root"] / "src" / "analysis" / "reports" / "equation_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
