"""一维同口径指标、界面轨迹与四场景对比表。"""
from __future__ import annotations

import csv
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from . import bands, definitions as defs, raw_chk
from .paths import (CACHE_DIR, ONE_D_CHK_DIR, SCENES, TABLE_DIR, ensure_output_dirs,
                    list_chk, scene_chk_dir)

SI_KEYS_1D = {
    "nele": "nele_mean", "tele_eV": "tele_eV_mean", "dens_targ": "dens_targ_mean",
    "gamma": "gamma_mean", "theta": "theta_mean",
}
COMPARE_MAP = {
    "log10_nele": ("log10_nele_vol", "log10_nele"),
    "dens": ("dens_vol", "dens"),
    "pres": ("pres_Mbar_vol", "pres"),
    "nele": ("nele_vol", "nele"),
    "tele_eV": ("tele_eV_vol", "tele_eV"),
    "dens_targ": ("dens_targ_vol", "dens_targ"),
    "Gamma_i": ("Gamma_i_vol", "gamma"),
    "Theta_e": ("Theta_e_vol", "theta"),
    "si_size_l1090_um": ("si_size_l1090_um_yt1024", "si_size_l1090_um"),
    "sigma_si_ugcm2": ("sigma_si_ugcm2", "sigma_si_ugcm2"),
    "si_q10_um": ("si_q10_um", "si_q10_um"),
    "si_q90_um": ("si_q90_um", "si_q90_um"),
    "xc_left_um": ("xc_left_um", "xc_left_um"),
    "xc_right_um": ("xc_right_um", "xc_right_um"),
    "xa_left_um": ("xa_left_um", "xa_left_um"),
    "xa_right_um": ("xa_right_um", "xa_right_um"),
    "tele_peak_eV": ("tele_peak_eV", "tele_peak_eV"),
    "dens_peak_gcc": ("dens_peak_gcc", "dens_peak_gcc"),
    "nele_peak_cmm3": ("nele_peak_cmm3", "nele_peak_cmm3"),
}


def _si_axial_mean(fr: dict, si_l: float, si_r: float, key: str) -> float:
    """一维 Si 区代表值：dens_targ 半高外缘之间所有格元的逐格量算术平均。"""
    if not (np.isfinite(si_l) and np.isfinite(si_r)):
        return float("nan")
    v = np.asarray(fr[key], dtype=float)
    mask = (fr["x"] >= si_l) & (fr["x"] <= si_r) & np.isfinite(v)
    return float(v[mask].mean()) if mask.any() else float("nan")


def _one_d_frame(path_str: str) -> dict[str, Any]:
    fr = raw_chk.read_1d_frame(path_str)
    # 与二维一致：log10(ne) 先逐格计算，再求区域平均；pres 用一维 chk_io 的 Mbar 换算。
    fr["log10_nele"] = np.log10(np.maximum(fr["nele"], 1.0e-30))
    crit = raw_chk.load_core("criteria")
    si_l, si_r, si_ref = crit.si_edges(fr["x"], fr["dens_targ"], fr["targ"])
    xc_l, xc_r = crit.xc_pair(fr["x"], fr["nele"])
    xa_l, xa_r = crit.xa_pair(fr["x"], fr["nele"], fr["tele_eV"], xc_l, xc_r)
    win = np.abs(fr["x"]) <= defs.SIZE_WINDOW_HALF_UM
    q10, q90, size_l1090 = bands.mass_quantile_edges(
        fr["x"][win], fr["dens_targ"][win], fr["dx_cm"][win])
    mass_all = float(np.sum(fr["dens_targ"] * fr["dx_cm"]))
    mass_win = float(np.sum(fr["dens_targ"][win] * fr["dx_cm"][win]))
    return {
        "chk": Path(path_str).name,
        "time_ns": float(fr["t_ns"]),
        "si_left_um": float(si_l), "si_right_um": float(si_r), "si_ref_gcc": float(si_ref),
        "si_q10_um": float(q10), "si_q90_um": float(q90),
        "si_size_l1090_um": float(size_l1090),
        "sigma_si_ugcm2": float(np.sum(fr["dens_targ"][win] * fr["dx_cm"][win]) * 1.0e6),
        "dens_poly_peak_gcc": float(np.nanmax(fr["dens_poly"])),
        "residual_dens_decomposition_max": float(np.nanmax(
            np.abs(fr["dens_gcc"] - fr["dens_targ"] - fr["dens_poly"]))),
        "si_window_fraction": float(mass_win / mass_all) if mass_all > 0 else float("nan"),
        "xc_left_um": float(xc_l), "xc_right_um": float(xc_r),
        "xa_left_um": float(xa_l), "xa_right_um": float(xa_r),
        "shok_cands": crit.shok_candidates(fr["x"], fr["shok"]),
        "tele_peak_eV": float(np.nanmax(fr["tele_eV"])),
        "dens_peak_gcc": float(np.nanmax(fr["dens_gcc"])),
        "nele_peak_cmm3": float(np.nanmax(fr["nele"])),
        "nele": _si_axial_mean(fr, si_l, si_r, "nele"),
        "log10_nele": _si_axial_mean(fr, si_l, si_r, "log10_nele"),
        "dens": _si_axial_mean(fr, si_l, si_r, "dens_gcc"),
        "pres": _si_axial_mean(fr, si_l, si_r, "pres_Mbar"),
        "tele_eV": _si_axial_mean(fr, si_l, si_r, "tele_eV"),
        "dens_targ": _si_axial_mean(fr, si_l, si_r, "dens_targ"),
        "gamma": _si_axial_mean(fr, si_l, si_r, "gamma"),
        "theta": _si_axial_mean(fr, si_l, si_r, "theta"),
    }


def _one_d_cache(limit: int = 0) -> Path:
    return CACHE_DIR / f"1d_series_{limit}.npz"


def _save_one_d(rows: list[dict[str, Any]], limit: int = 0) -> None:
    ensure_output_dirs()
    keys = [k for k in rows[0] if k not in ("shok_cands", "chk")]
    payload = {k: np.array([r[k] for r in rows], dtype=float) for k in keys}
    payload["chk"] = np.array([r["chk"] for r in rows])
    payload["shok_cands_json"] = np.array(json.dumps([r["shok_cands"] for r in rows]))
    np.savez_compressed(_one_d_cache(limit), **payload)
    with (TABLE_DIR / "1d_interfaces.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in keys})


def build_1d_series(limit: int = 0, workers: int = 4, refresh: bool = False) -> dict[str, Any]:
    """从一维 chk 实时读取并派生全帧时间序列；默认并行。"""
    cache = _one_d_cache(limit)
    if cache.is_file() and not refresh:
        return load_1d_series(limit)
    files = list_chk(ONE_D_CHK_DIR, limit)
    if not files:
        raise FileNotFoundError(ONE_D_CHK_DIR)
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for p in files:
            rows.append(_one_d_frame(str(p)))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_one_d_frame, str(p)): p for p in files}
            for fut in as_completed(futures):
                rows.append(fut.result())
    rows.sort(key=lambda r: r["time_ns"])
    _save_one_d(rows, limit)
    return load_1d_series(limit)


def load_1d_series(limit: int = 0) -> dict[str, Any]:
    d = np.load(_one_d_cache(limit), allow_pickle=False)
    out = {k: np.asarray(d[k]) for k in d.files if k != "shok_cands_json"}
    out["shok_cands"] = json.loads(str(d["shok_cands_json"]))
    return out


def finalize_1d_shock(series: dict[str, Any] | None = None, limit: int = 0) -> dict[str, np.ndarray]:
    """复用一维 shock_track/velocity 的完整筛选链，补齐界面运动指标。"""
    s = series if series is not None else load_1d_series(limit)
    shock = raw_chk.load_core("shock_track")
    velocity = raw_chk.load_core("velocity")
    t = np.asarray(s["time_ns"], dtype=float)
    trajs = shock.build_trajectories(t, s["shok_cands"])
    out: dict[str, np.ndarray] = {
        "time_ns": t,
        "xa_left_um": np.asarray(s["xa_left_um"], dtype=float),
        "xa_right_um": np.asarray(s["xa_right_um"], dtype=float),
    }
    for side in ("l", "r"):
        xa = out[f"xa_{'left' if side == 'l' else 'right'}_um"]
        sel = shock.select_shock(trajs, side, t, xa, verbose=False)
        if sel is None:
            xs, vs = np.full(t.shape, np.nan), np.full(t.shape, np.nan)
        else:
            xs, vs = shock.final_series(sel, t)
        out[f"xs_{'left' if side == 'l' else 'right'}_um"] = xs
        out[f"vs_{'left' if side == 'l' else 'right'}_um_ns"] = vs
        m = np.isfinite(xa)
        va = np.full(t.shape, np.nan)
        if m.sum() >= 9:
            va[m] = velocity.velocity_chain(t[m], xa[m])
        out[f"va_{'left' if side == 'l' else 'right'}_um_ns"] = va
    np.savez_compressed(CACHE_DIR / f"1d_shock_final_{limit}.npz", **out)
    return out


def _interp(t_ref: np.ndarray, v_ref: np.ndarray, t: float) -> float:
    return float(np.interp(t, t_ref, v_ref))


def build_comparison_tables(n_bins: int = defs.N_BINS, one_d_limit: int = 0) -> dict[str, Path]:
    """逐帧读取 diag_py 缓存（原始数据实时提取所得）并与一维时间序列对比。"""
    ensure_output_dirs()
    one = load_1d_series(one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    compare_rows: list[dict[str, Any]] = []
    si_rows: list[dict[str, Any]] = []
    for scene in SCENES:
        files = sorted(CACHE_DIR.glob(f"2d_{scene}_chk*_bins{n_bins}.npz"))
        for fp in files:
            fr = bands.load_frame_cache(fp)
            t = float(fr["time_s"]) * 1.0e9
            for band in fr["bands"]:
                for label, (k2, k1) in COMPARE_MAP.items():
                    v2 = float(band["metrics"].get(k2, band["region"].get(k2, np.nan)))
                    if k1 in one:
                        v1 = _interp(t1, np.asarray(one[k1], dtype=float), t)
                    else:
                        v1 = float("nan")
                    rel = (v2 - v1) / v1 if np.isfinite(v1) and v1 != 0 else float("nan")
                    compare_rows.append({
                        "scene": scene, "band_x_um": band["band_x_um"], "time_ns": t,
                        "metric": label, "value_1d": v1, "value_2d": v2,
                        "relative_diff": rel, "source_2d": "per-cell derived then volume-weighted",
                    })
                si_rows.append({
                    "scene": scene, "band_x_um": band["band_x_um"], "time_ns": t,
                    **{f"2d_{k}": float(band["region"][f"{k}_vol"]) for k in defs.REGION_FIELDS if k not in ("tele_eV",)},
                    "2d_tele_eV": float(band["region"]["tele_eV_vol"]),
                    **{f"2d_{k}": float(band["metrics"][k]) for k in
                       ("si_size_l1090_um_yt1024", "sigma_si_ugcm2", "si_window_fraction")},
                    **{f"1d_{k}": _interp(t1, np.asarray(one[k], dtype=float), t) for k in
                       ("nele", "tele_eV", "dens_targ", "gamma", "theta",
                        "si_size_l1090_um", "sigma_si_ugcm2")},
                })

    compare_csv = TABLE_DIR / "comparison_1d_2d_live.csv"
    with compare_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["scene", "band_x_um", "time_ns", "metric",
                                          "value_1d", "value_2d", "relative_diff", "source_2d"])
        w.writeheader()
        w.writerows(compare_rows)
    si_csv = TABLE_DIR / "si_region_live.csv"
    if si_rows:
        with si_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(si_rows[0].keys()))
            w.writeheader()
            w.writerows(si_rows)
    formula_csv = TABLE_DIR / "formula_trace.csv"
    with formula_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "definition", "inputs", "source", "note"])
        w.writeheader()
        w.writerows(defs.FORMULA_ROWS)
    return {"comparison": compare_csv, "si_region": si_csv, "formulas": formula_csv}


def areal_density_table(n_bins: int = defs.N_BINS, one_d_limit: int = 0) -> Path:
    """Si 面密度 = 直接积分 ρ_Si；size = L10-90，均为新定义。"""
    ensure_output_dirs()
    one = load_1d_series(one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    rows = []
    for scene in SCENES:
        for fp in sorted(CACHE_DIR.glob(f"2d_{scene}_chk*_bins{n_bins}.npz")):
            fr = bands.load_frame_cache(fp)
            t = float(fr["time_s"]) * 1.0e9
            for band in fr["bands"]:
                rows.append({
                    "scene": scene, "band_x_um": band["band_x_um"], "time_ns": t,
                    "2d_sigma_si_ugcm2": float(band["metrics"]["sigma_si_ugcm2"]),
                    "1d_sigma_si_ugcm2": _interp(
                        t1, np.asarray(one["sigma_si_ugcm2"], dtype=float), t),
                    "2d_si_size_l1090_um": float(band["metrics"]["si_size_l1090_um_yt1024"]),
                    "1d_si_size_l1090_um": _interp(
                        t1, np.asarray(one["si_size_l1090_um"], dtype=float), t),
                    "definition": "sigma_Si = 100*integral(rho_Si dz[um]); size = L10-90 from Si mass CDF in [-80,80] um",
                })
    out = TABLE_DIR / "areal_density_live.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return out


def amr_diagnostic_table(frames_per_scene: int = 3) -> Path:
    ensure_output_dirs()
    rows = []
    for scene in SCENES:
        chks = list_chk(scene_chk_dir(scene))
        picks = [chks[0], chks[len(chks) // 2], chks[-1]][:frames_per_scene]
        for p in picks:
            rows.append(bands.amr_diagnostic(p, scene))
    out = TABLE_DIR / "amr_diagnostics.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return out
