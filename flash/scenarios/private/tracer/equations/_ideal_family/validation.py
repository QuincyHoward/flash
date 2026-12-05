from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from flash.output_pro.hdf5pro.flash_hdf5 import FlashHDF5File

from .radiation_variables import custom_chk_vars, radiation_group_vars
from .runner import scene_paths
from .spec import SceneSpec


def _find_chk(spec: SceneSpec) -> list[Path]:
    out = scene_paths(spec)["output"]
    files = sorted(out.rglob("*chk*"))
    return [p for p in files if p.is_file() and p.suffix not in {".json", ".log"}]


def _flat(f: FlashHDF5File, name: str) -> np.ndarray:
    arr = np.asarray(f.read_var(name), dtype=np.float64)
    return arr.reshape(-1)


def _x_grid(f: FlashHDF5File, ncells_per_block: int) -> np.ndarray:
    bbox = np.asarray(f.read_dataset("bounding box"), dtype=np.float64)
    nblocks = bbox.shape[0]
    dx = (bbox[:, 0, 1] - bbox[:, 0, 0]) / ncells_per_block
    x0 = bbox[:, 0, 0][:, None] + dx[:, None] * (np.arange(ncells_per_block) + 0.5)
    return x0.reshape(-1)


def _finite_stats(a: np.ndarray) -> dict:
    a = np.asarray(a, dtype=np.float64)
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"n": 0, "median": None, "max_abs": None}
    return {
        "n": int(a.size),
        "median": float(np.median(np.abs(a))),
        "max_abs": float(np.max(np.abs(a))),
    }


def _mask_stats(a: np.ndarray, mask: np.ndarray) -> dict:
    a = np.asarray(a, dtype=np.float64)[mask]
    a = a[np.isfinite(a)]
    if a.size == 0:
        return {"n": 0, "mean": None, "median": None, "max_abs": None, "min": None, "max": None}
    return {
        "n": int(a.size),
        "mean": float(np.mean(a)),
        "median": float(np.median(a)),
        "max_abs": float(np.max(np.abs(a))),
        "min": float(np.min(a)),
        "max": float(np.max(a)),
    }


def validate_scene(spec: SceneSpec) -> dict:
    chks = _find_chk(spec)
    report: dict = {"scene": spec.scene_name, "n_chk": len(chks), "status": "INTERIM"}
    if not chks:
        report["reason"] = "no checkpoint files found"
        return report

    first = chks[0]
    last = chks[-1]
    report["first_chk"] = str(first)
    report["last_chk"] = str(last)

    with FlashHDF5File(str(first)) as f:
        names = set(f.varnames)
        expected = custom_chk_vars(spec.mgd_groups, with_closure=True)
        report["missing_vars"] = sorted(set(expected) - names)
        report["native_vars"] = {v: v in names for v in ["erad", "prad", "trad", "emis", "absr", "mgdc", "cond", "fllm"]}
        groups = radiation_group_vars(spec.mgd_groups)
        report["group_vars"] = {k: sum(v in names for v in vals) for k, vals in groups.items()}
        report["runtime_groups"] = f.runtime_params.get("rt_mgdnumbgroups", spec.mgd_groups)
        report["time_first"] = float(f.real_scalars.get("time", 0.0))
        report["dt_first"] = float(f.real_scalars.get("dt", 0.0))

        nx = int(f.integer_scalars.get("nxb", 16))
        x = _x_grid(f, nx)
        dens = _flat(f, "dens")
        targ = _flat(f, "targ")
        dens_targ = dens * targ
        peak = float(np.max(dens_targ))
        half = dens_targ >= 0.5 * peak
        report["geometry"] = {
            "xmin": float(np.min(x)),
            "xmax": float(np.max(x)),
            "targ_peak_density": peak,
            "targ_peak_x": float(x[int(np.argmax(dens_targ))]),
            "fwhm_cells": int(np.count_nonzero(half)),
            "fwhm_xmin": float(np.min(x[half])) if np.any(half) else None,
            "fwhm_xmax": float(np.max(x[half])) if np.any(half) else None,
        }

        if all(v in names for v in ("pele", "eele", "dens")):
            pele = _flat(f, "pele")
            eele = _flat(f, "eele")
            ratio_e = pele / np.maximum(dens * eele, 1e-300)
            report["ideal_eos_electron_ratio"] = _finite_stats(ratio_e - 2.0 / 3.0)
        if all(v in names for v in ("pion", "eion", "dens")):
            pion = _flat(f, "pion")
            eion = _flat(f, "eion")
            ratio_i = pion / np.maximum(dens * eion, 1e-300)
            report["ideal_eos_ion_ratio"] = _finite_stats(ratio_i - 2.0 / 3.0)
        if all(v in names for v in ("prad", "dens", "erad")):
            prad = _flat(f, "prad")
            erad = _flat(f, "erad")
            report["radiation_eos"] = _finite_stats(prad - dens * erad / 3.0)

    with FlashHDF5File(str(last)) as f:
        names = set(f.varnames)
        nx = int(f.integer_scalars.get("nxb", 16))
        x = _x_grid(f, nx)
        dens = _flat(f, "dens")
        targ = _flat(f, "targ")
        mask = (dens * targ) >= 0.5 * np.max(dens * targ)
        diag: dict[str, dict] = {}
        diag_names = ["mgdc", "emis", "absr", "prad", "erad", "cond", "fllm"]
        for key in ("group_flux", "group_source", "group_emission",
                    "group_absorption", "group_diffusion", "group_limiter"):
            diag_names.extend(groups[key])
        for var in diag_names:
            if var in names:
                diag[var] = _mask_stats(_flat(f, var), mask)
        report["radiation_diagnostics_fwhm"] = diag
        if "prad" in names:
            prad = np.asarray(f.read_var("prad"), dtype=np.float64).reshape(-1)
            order = np.argsort(x)
            xs = x[order]
            grad = np.gradient(prad[order], xs)
            accel = -grad / np.maximum(dens[order], 1e-300)
            report["rad_pressure_accel_fwhm"] = _mask_stats(accel, mask[order])

    values: dict[str, list[float]] = {}
    for p in chks:
        with FlashHDF5File(str(p)) as f:
            names = set(f.varnames)
            for v in ("cto", "chy", "cra", "cdf", "cso", "cla", "chx", "cox", "ceu", "cii", "crr"):
                if v in names:
                    values.setdefault(v, []).append(float(np.median(_flat(f, v))))
            if all(r in names for r in groups["group_energy"]) and "erad" in names:
                rs = np.sum(np.column_stack([_flat(f, r) for r in groups["group_energy"]]), axis=1)
                er = _flat(f, "erad")
                denom = np.maximum(np.abs(er), 1e-300)
                values.setdefault("group_rel_err", []).append(float(np.median(np.abs(rs - er) / denom)))

    def latest(name: str) -> float | None:
        return values[name][-1] if name in values and values[name] else None

    cto, chy, cra, cdf, cso = (latest(v) for v in ("cto", "chy", "cra", "cdf", "cso"))
    if None not in (cto, chy, cra, cdf, cso):
        report["R_tot"] = cto - (chy + cra + cdf + cso)
    cla, chx, cox = (latest(v) for v in ("cla", "chx", "cox"))
    if None not in (cla, chx, cox) and cso is not None:
        report["R_src"] = cso - (cla + chx + cox)
    ceu, cii, crr = (latest(v) for v in ("ceu", "cii", "crr"))
    if None not in (ceu, cii, crr) and cto is not None:
        report["R_comp"] = cto - (ceu + cii + crr)
    report["group_rel_err"] = latest("group_rel_err")
    report["radiation_components"] = {"cra": cra, "crr": crr, "ceu": ceu, "cdf": cdf, "cla": cla, "chx": chx}

    gates = {
        "variables_complete": not report["missing_vars"],
        "geometry_finite": math.isfinite(report["geometry"]["targ_peak_density"]) and report["geometry"]["fwhm_cells"] > 0,
        "radiation_group_count": int(report.get("runtime_groups", -1)) == spec.mgd_groups,
        "R_tot_median": abs(report.get("R_tot", math.inf)) < 1e-4 if "R_tot" in report else False,
        "R_src_median": abs(report.get("R_src", math.inf)) < 1e-4 if "R_src" in report else False,
        "R_comp_median": abs(report.get("R_comp", math.inf)) < 1e-4 if "R_comp" in report else False,
        "group_consistency": (report.get("group_rel_err") is not None and report["group_rel_err"] < 1e-4),
    }
    report["gates"] = gates
    closure_nonzero = any(abs(v or 0.0) > 0.0 for v in report["radiation_components"].values())
    report["closure_accumulators_nonzero"] = closure_nonzero
    report["status"] = (
        "PASS" if all(gates.values()) and closure_nonzero
        else "PASS_WITH_LIMITATION" if all(gates.values())
        else "INTERIM"
    )
    return report


def write_validation_report(spec: SceneSpec) -> Path:
    report = validate_scene(spec)
    out = scene_paths(spec)["root"] / "src" / "analysis" / "reports" / "validation_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
