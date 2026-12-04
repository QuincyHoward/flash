"""二维带状提取：ds.box + create_profile 复现 + 逐格派生后分箱。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from . import definitions as defs
from . import raw_chk
from .paths import frame_cache_path

PROFILE_FIELDS = ("dens", "tele_eV", "targ", "shok", "depo", "nele", "dens_targ", "dens_poly", "Gamma_i", "Theta_e",
                  "pres_Mbar", "log10_nele")
REGION_FIELDS = defs.REGION_FIELDS


def _legacy_field(prof, name: str, n_bins: int) -> np.ndarray:
    try:
        return np.asarray(prof["flash", name], dtype=np.float64)
    except Exception:
        return np.full(n_bins, np.nan, dtype=np.float64)


def _nanmax(a: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float64)
    a = a[np.isfinite(a)]
    return float(a.max()) if a.size else float("nan")


def _trapz_finite(y: np.ndarray, x: np.ndarray) -> float:
    m = np.isfinite(y)
    return float(np.trapezoid(y[m], x[m])) if m.sum() >= 2 else float("nan")


def bin_edges_from_centers(centers: np.ndarray) -> np.ndarray:
    centers = np.asarray(centers, dtype=np.float64)
    half = 0.5 * (centers[1] - centers[0])
    return np.concatenate(([centers[0] - half], centers + half))


def mass_quantile_edges(axial_um: np.ndarray, dens_targ: np.ndarray, volume: np.ndarray,
                        q_lo: float = 0.10, q_hi: float = 0.90) -> tuple[float, float, float]:
    """按 ρ_Si×体积权重求累积质量分位数，返回 (q_lo, q_hi, q_hi-q_lo) [µm]。"""
    x = np.asarray(axial_um, dtype=np.float64)
    w = np.asarray(dens_targ, dtype=np.float64) * np.asarray(volume, dtype=np.float64)
    ok = np.isfinite(x) & np.isfinite(w) & (w > 0)
    if ok.sum() < 2:
        return float("nan"), float("nan"), float("nan")
    xs, ws = x[ok], w[ok]
    order = np.argsort(xs)
    xs, ws = xs[order], ws[order]
    cdf = np.cumsum(ws) / np.sum(ws)
    x_lo = float(np.interp(q_lo, cdf, xs))
    x_hi = float(np.interp(q_hi, cdf, xs))
    return x_lo, x_hi, x_hi - x_lo


def band_area_cm2(coordinate_system: str, band_x: float,
                  half: float = defs.BAND_HALF_UM) -> float:
    """横向带真实截面积：cartesian 单位深度条带，cylindrical 环带。"""
    lo_cm = (band_x - half) * 1.0e-4
    hi_cm = (band_x + half) * 1.0e-4
    if "cyl" in str(coordinate_system).lower():
        return float(np.pi * (hi_cm * hi_cm - lo_cm * lo_cm))
    return float((hi_cm - lo_cm) * 1.0)


def sigma_si_ugcm2(axial_um: np.ndarray, dens_targ: np.ndarray, volume: np.ndarray,
                   area_cm2: float | None = None) -> float:
    """生产口径：给定真实截面积时直接积分；缺省保留旧口径作审计对照。"""
    if area_cm2 is not None:
        return sigma_si_ugcm2_with_area(dens_targ, volume, area_cm2)
    x = np.asarray(axial_um, dtype=np.float64)
    rho = np.asarray(dens_targ, dtype=np.float64)
    vol = np.asarray(volume, dtype=np.float64)
    ok = np.isfinite(x) & np.isfinite(rho) & np.isfinite(vol) & (vol > 0)
    if ok.sum() < 2:
        return float("nan")
    x, rho, vol = x[ok], rho[ok], vol[ok]
    span_cm = (float(np.max(x)) - float(np.min(x))) * 1.0e-4
    area = float(np.sum(vol)) / span_cm if span_cm > 0 else float("nan")
    if not np.isfinite(area) or area <= 0:
        return float("nan")
    return float(np.sum(rho * vol) / area * 1.0e6)


def sigma_si_ugcm2_by_area(axial_um: np.ndarray, dy_cm: np.ndarray,
                           dens_targ: np.ndarray, volume: np.ndarray) -> float:
    """审计用修正口径：横向带截面积 A=ΣV/Σdy，避免格心跨度低估面积。"""
    x = np.asarray(axial_um, dtype=np.float64)
    dy = np.asarray(dy_cm, dtype=np.float64)
    rho = np.asarray(dens_targ, dtype=np.float64)
    vol = np.asarray(volume, dtype=np.float64)
    ok = np.isfinite(x) & np.isfinite(dy) & np.isfinite(rho) & np.isfinite(vol) & (dy > 0) & (vol > 0)
    if ok.sum() < 2:
        return float("nan")
    x, dy, rho, vol = x[ok], dy[ok], rho[ok], vol[ok]
    span_cm = (float(np.max(x + dy * 0.5)) - float(np.min(x - dy * 0.5))) * 1.0e-4
    area = float(np.sum(vol) / span_cm) if span_cm > 0 else float("nan")
    if not np.isfinite(area) or area <= 0:
        return float("nan")
    return float(np.sum(rho * vol) / area * 1.0e6)


def read_yt_profile_all(source, band_x: float, half: float = defs.SIZE_WINDOW_HALF_UM,
                        n_bins: int = 1024) -> dict[str, np.ndarray]:
    """审计用 yt 全量剖面：原始场由 yt 投影，派生量按同一公式在剖面上计算。"""
    import yt

    from flash.output_pro.hdf5pro import (electron_degeneracy_parameter,
                                          ion_coupling_parameter)

    ds = raw_chk.open_yt(source) if isinstance(source, (str, Path)) else source
    _register_yt_plot_fields(ds)
    axis = ds.coordinates.axis_name[1]
    left = ds.domain_left_edge.copy()
    right = ds.domain_right_edge.copy()
    left[0] = ds.quan(band_x - defs.BAND_HALF_UM, "um").to("code_length")
    right[0] = ds.quan(band_x + defs.BAND_HALF_UM, "um").to("code_length")
    left[1] = ds.quan(-half, "um").to("code_length")
    right[1] = ds.quan(half, "um").to("code_length")
    box = ds.box(left, right)
    keys = ("dens", "ye", "sumy", "targ", "poly", "cham", "tele", "tion", "trad",
            "shok", "depo", "pres", "dens_targ", "dens_poly")
    prof = yt.create_profile(box, [("index", axis)],
                             fields=[("flash", key) for key in keys],
                             n_bins=n_bins, weight_field=("flash", "cell_volume"),
                             accumulation=False)
    out: dict[str, np.ndarray] = {"centers": np.asarray(prof.x.to("um").d, dtype=float)}
    for key in keys:
        out[key] = np.asarray(prof[("flash", key)].d, dtype=float)

    dens, ye, sumy = out["dens"], out["ye"], out["sumy"]
    nele = ye * dens * defs.NA
    nion = sumy * dens * defs.NA
    zbar = np.where(sumy > 0, ye / np.maximum(sumy, 1e-300), 0.0)
    out.update({
        "nele": nele,
        "nion": nion,
        "zbar": zbar,
        "tele_eV": out["tele"] / 11604.518,
        "tion_eV": out["tion"] / 11604.518,
        "trad_eV": out["trad"] / 11604.518,
        "pres_Mbar": out["pres"] * 1.0e-12,
        "log10_nele": np.log10(np.maximum(nele, 1.0e-30)),
        "Gamma_i": np.asarray(ion_coupling_parameter(nion, out["tion"], zbar), dtype=float),
        "Theta_e": np.asarray(electron_degeneracy_parameter(nele, out["tele"]), dtype=float),
        "res_nele": np.zeros_like(dens),
        "res_nion": np.zeros_like(dens),
        "res_zbar": np.zeros_like(dens),
    })
    return out


def sigma_si_ugcm2_with_area(dens_targ: np.ndarray, volume: np.ndarray,
                             area_cm2: float) -> float:
    """审计用：给定横向带真实截面积，直接积分 ρSi 得 µg/cm²。"""
    rho = np.asarray(dens_targ, dtype=np.float64)
    vol = np.asarray(volume, dtype=np.float64)
    ok = np.isfinite(rho) & np.isfinite(vol) & (vol > 0)
    if not np.isfinite(area_cm2) or area_cm2 <= 0 or ok.sum() < 2:
        return float("nan")
    return float(np.sum(rho[ok] * vol[ok]) / area_cm2 * 1.0e6)


def density_residual_stats(dens: np.ndarray, dens_targ: np.ndarray,
                           dens_poly: np.ndarray) -> dict[str, float]:
    """统计 residual=dens-dens_targ-dens_poly 的量级。"""
    d = np.asarray(dens, dtype=np.float64)
    r = d - np.asarray(dens_targ, dtype=np.float64) - np.asarray(dens_poly, dtype=np.float64)
    r = r[np.isfinite(r)]
    if r.size == 0:
        return {"max_abs": float("nan"), "median": float("nan"), "p99": float("nan")}
    return {
        "max_abs": float(np.max(np.abs(r))),
        "median": float(np.median(r)),
        "p99": float(np.percentile(np.abs(r), 99)),
    }


def bin_stats(axial: np.ndarray, values: np.ndarray, edges: np.ndarray,
              weights: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """逐 bin 统计；values 已是逐格派生的物理量。空 bin 返回 NaN，不以 0 代替。"""
    axial = np.asarray(axial, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    n = edges.size - 1
    idx = np.floor((axial - edges[0]) / (edges[1] - edges[0])).astype(np.int64)
    valid = (idx >= 0) & (idx < n) & np.isfinite(values)
    idx = idx[valid]
    val = values[valid]

    if weights is None:
        w = np.ones(val.size, dtype=np.float64)
    else:
        w = np.asarray(weights, dtype=np.float64)[valid]
        w = w[np.isfinite(w) & (w > 0)]
        if w.size != val.size:
            keep = np.isfinite(np.asarray(weights, dtype=np.float64)[valid]) & (np.asarray(weights, dtype=np.float64)[valid] > 0)
            val = values[valid][keep]
            w = np.asarray(weights, dtype=np.float64)[valid][keep]

    count = np.bincount(idx, minlength=n).astype(np.float64)
    wsum = np.bincount(idx, weights=w, minlength=n)
    with np.errstate(divide="ignore", invalid="ignore"):
        wmean = np.where(wsum > 0, np.bincount(idx, weights=w * val, minlength=n) / wsum, np.nan)
        amean = np.where(count > 0, np.bincount(idx, weights=val, minlength=n) / np.maximum(count, 1), np.nan)
        wvar = np.where(wsum > 0, np.bincount(idx, weights=w * val * val, minlength=n) / wsum - wmean**2, np.nan)
    return {"mean": wmean, "arithmetic": amean, "std": np.sqrt(np.maximum(wvar, 0.0)),
            "count": count, "weight": wsum}


def _register_yt_plot_fields(ds) -> None:
    """注册绘图用 yt 派生场；AMR 选带/体加权仍由 yt 自带接口处理。"""
    dens_unit = str(ds.field_info[("flash", "dens")].units)
    fields = {
        ("flash", "dens_targ"): (
            lambda field, data: data["flash", "dens"] * data["flash", "targ"], dens_unit),
        ("flash", "dens_poly"): (
            lambda field, data: data["flash", "dens"] * data["flash", "poly"], dens_unit),
    }
    for name, (func, units) in fields.items():
        ds.add_field(name, function=func, sampling_type="cell", units=units,
                     force_override=True)


def read_yt_profile(source, band_x: float, half: float = defs.SIZE_WINDOW_HALF_UM,
                    n_bins: int = 1024) -> dict[str, np.ndarray]:
    """用 yt ds.box + create_profile 做横向 ±5 µm 带向堆叠方向的体加权投影。"""
    import yt

    ds = raw_chk.open_yt(source) if isinstance(source, (str, Path)) else source
    _register_yt_plot_fields(ds)
    axis = ds.coordinates.axis_name[1]
    left = ds.domain_left_edge.copy()
    right = ds.domain_right_edge.copy()
    left[0] = ds.quan(band_x - defs.BAND_HALF_UM, "um").to("code_length")
    right[0] = ds.quan(band_x + defs.BAND_HALF_UM, "um").to("code_length")
    left[1] = ds.quan(-half, "um").to("code_length")
    right[1] = ds.quan(half, "um").to("code_length")
    box = ds.box(left, right)
    field_map = {
        "dens": ("flash", "dens"),
        "dens_targ": ("flash", "dens_targ"),
        "dens_poly": ("flash", "dens_poly"),
        "targ": ("flash", "targ"),
    }
    prof = yt.create_profile(box, [("index", axis)], fields=list(field_map.values()),
                             n_bins=n_bins, weight_field=("flash", "cell_volume"),
                             accumulation=False)
    out: dict[str, np.ndarray] = {"centers": np.asarray(prof.x.to("um").d, dtype=float)}
    for key, field in field_map.items():
        out[key] = np.asarray(prof[field].d, dtype=float)
    return out


def _region_stats(ba: dict, derived: dict, si_l: float, si_r: float) -> dict[str, float]:
    out: dict[str, float] = {}
    if not (np.isfinite(si_l) and np.isfinite(si_r)):
        for k in REGION_FIELDS:
            out[f"{k}_vol"] = float("nan")
            out[f"{k}_vol_std"] = float("nan")
            out[f"{k}_arith"] = float("nan")
            out[f"{k}_arith_std"] = float("nan")
        return out
    y = ba["axial_um"]
    # Si 区由 dens_targ 半高的两个外缘确定；平均值只对该轴向区间内的格元计算。
    # targ>=0.5 仅用于 si_edges 中确定参考水平，不再作为额外硬掩码，
    # 否则靶混合后 targ<0.5 会让本可计算的区域平均提前变成 NaN。
    mask = (y >= si_l) & (y <= si_r) & np.isfinite(y)
    vol = ba["volume_cm3"]
    for k in REGION_FIELDS:
        v = derived[k] if k in derived else ba.get(k)
        v = np.asarray(v, dtype=np.float64)
        m = mask & np.isfinite(v)
        if m.any():
            vals = v[m]
            out[f"{k}_arith"] = float(vals.mean())
            out[f"{k}_arith_std"] = float(vals.std())
            w = vol[m]
            if np.sum(w) > 0:
                mean = float(np.sum(vals * w) / np.sum(w))
                out[f"{k}_vol"] = mean
                out[f"{k}_vol_std"] = float(np.sqrt(max(np.sum(w * (vals - mean) ** 2) / np.sum(w), 0.0)))
            else:
                out[f"{k}_vol"] = float("nan")
                out[f"{k}_vol_std"] = float("nan")
        else:
            out[f"{k}_arith"] = float("nan")
            out[f"{k}_arith_std"] = float("nan")
            out[f"{k}_vol"] = float("nan")
            out[f"{k}_vol_std"] = float("nan")
    return out


def _band_metrics(centers: np.ndarray, prof: dict[str, np.ndarray]) -> dict[str, float]:
    crit = raw_chk.load_core("criteria")
    order = np.argsort(centers)
    arrays = [centers[order]] + [np.asarray(prof[k])[order] for k in
                                 ("dens", "tele_eV", "nele", "dens_targ", "targ", "shok", "depo")]
    valid = np.all(np.isfinite(np.vstack(arrays)), axis=0)
    if valid.any():
        idx = np.flatnonzero(valid)
        arrays = [a[idx[0]:idx[-1] + 1] for a in arrays]
    y, dens, tele, nele, dtarg, targ, shok, depo = arrays
    # 跨度内部若有孤立空箱，按 0 处理；跨度外的空箱不参与判据
    dens, tele, nele, dtarg, targ, shok, depo = (
        np.where(np.isfinite(a), a, 0.0) for a in (dens, tele, nele, dtarg, targ, shok, depo))
    si_l, si_r, si_ref = crit.si_edges(y, dtarg, targ)
    xc_l = crit.first_upcross(y, nele, crit.N_C)
    xc_r = crit.first_upcross(y[::-1].copy(), nele[::-1].copy(), crit.N_C)
    xa_l, xa_r = crit.xa_pair(y, nele, tele, xc_l, xc_r)
    cands = crit.shok_candidates(y, shok)
    return {
        "si_left_um": float(si_l), "si_right_um": float(si_r),
        "si_ref_gcc": float(si_ref),
        "xc_left_um": float(xc_l), "xc_right_um": float(xc_r),
        "xa_left_um": float(xa_l), "xa_right_um": float(xa_r),
        "shock_x_um": float(cands[0]) if cands else float("nan"),
        "tele_peak_eV": _nanmax(tele), "dens_peak_gcc": _nanmax(dens),
        "nele_peak_cmm3": _nanmax(nele), "depo_max": _nanmax(depo),
        "depo_integral": _trapz_finite(depo, y),
    }


def _flatten_band(prefix: str, band: dict) -> dict[str, np.ndarray]:
    out: dict[str, np.ndarray] = {}
    for key, val in band.items():
        if key == "detail":
            continue
        if isinstance(val, dict):
            for sub, scalar in val.items():
                out[f"{prefix}{key}_{sub}"] = np.asarray(scalar)
        else:
            out[f"{prefix}{key}"] = np.asarray(val)
    if band.get("detail"):
        for key, val in band["detail"].items():
            out[f"{prefix}detail_{key}"] = np.asarray(val)
    return out


def extract_frame(path: Path, scene: str, n_bins: int = defs.N_BINS,
                  with_detail: bool = False, refresh: bool = False) -> dict[str, Any]:
    """单帧四带实时提取；每个 chk 只 load 一次，结果按帧缓存。"""
    cache = frame_cache_path(scene, int(path.name.rsplit("_", 1)[-1]), n_bins)
    if cache.is_file() and not refresh and not with_detail:
        return load_frame_cache(cache)

    from flash.output_pro.hdf5pro import FlashHDF5File

    ff = FlashHDF5File(str(path))
    try:
        t_s = float(ff.simulation_time)
    finally:
        ff.close()
    ds = raw_chk.open_yt(path)

    bands: list[dict[str, Any]] = []
    for i, x0 in enumerate(defs.BANDS_UM):
        ba = raw_chk.band_arrays(ds, scene, x0)
        prof, centers = raw_chk.legacy_profile(ba["band"], ba["axial_field"], n_bins)
        edges = bin_edges_from_centers(centers)
        derived = raw_chk.derive_cells(ba)
        all_cells = {**ba, **derived}

        profile: dict[str, np.ndarray] = {}
        stats: dict[str, np.ndarray] = {}
        for name in PROFILE_FIELDS:
            src = all_cells.get(name)
            if src is None:
                src = np.zeros_like(ba["axial_um"])
            s = bin_stats(ba["axial_um"], src, edges, ba["volume_cm3"])
            profile[name] = s["mean"]
            stats[f"std_{name}"] = s["std"]
        stats["count"] = bin_stats(ba["axial_um"], ba["axial_um"], edges, ba["volume_cm3"])["count"]

        si_l = _band_metrics(centers, profile)["si_left_um"]
        si_r = _band_metrics(centers, profile)["si_right_um"]
        region = _region_stats(ba, derived, si_l, si_r)
        metrics = _band_metrics(centers, profile)
        win = np.abs(ba["axial_um"]) <= defs.SIZE_WINDOW_HALF_UM
        q10, q90, size_l1090 = mass_quantile_edges(
            ba["axial_um"][win], derived["dens_targ"][win], ba["volume_cm3"][win])
        mass_all = float(np.sum(derived["dens_targ"] * ba["volume_cm3"]))
        mass_win = float(np.sum(derived["dens_targ"][win] * ba["volume_cm3"][win]))
        metrics.update({
            "si_q10_um": float(q10), "si_q90_um": float(q90),
            "si_size_l1090_um": float(size_l1090),
            "sigma_si_ugcm2": sigma_si_ugcm2(
                ba["axial_um"][win], derived["dens_targ"][win], ba["volume_cm3"][win],
                area_cm2=band_area_cm2(scene, x0)),
            "si_window_fraction": float(mass_win / mass_all) if mass_all > 0 else float("nan"),
        })

        band: dict[str, Any] = {
            "band_x_um": float(x0),
            "centers": centers,
            "profile": profile,
            "stats": stats,
            "region": region,
            "metrics": metrics,
            "legacy_dens": _legacy_field(prof, "dens", n_bins),
            "legacy_tele": _legacy_field(prof, "tele", n_bins),
        }
        if with_detail:
            band["detail"] = {
                "axial_um": ba["axial_um"], "transverse_um": ba["transverse_um"],
                "volume_cm3": ba["volume_cm3"], "grid_level": ba["grid_level"],
                "dens": ba["dens"], "tele_eV": derived["tele_eV"],
                "nele": derived["nele"], "dens_targ": derived["dens_targ"],
                "Gamma_i": derived["Gamma_i"], "Theta_e": derived["Theta_e"],
            }
        bands.append(band)

    result: dict[str, Any] = {
        "scene": scene, "chk": path.name, "chk_index": int(path.name.rsplit("_", 1)[-1]),
        "time_s": t_s, "n_bins": n_bins, "bands": bands,
    }
    if not with_detail:
        payload: dict[str, np.ndarray] = {
            "meta": np.array(json.dumps({k: result[k] for k in ("scene", "chk", "chk_index", "time_s", "n_bins")})),
            "sigma_si_area_v2_done": np.array(1, dtype=np.int8),
        }
        for i, band in enumerate(bands):
            payload.update(_flatten_band(f"b{i}_", band))
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache, **payload)
    return result


def load_frame_cache(path: Path) -> dict[str, Any]:
    d = np.load(path, allow_pickle=False)
    meta = json.loads(str(d["meta"]))
    bands: list[dict[str, Any]] = []
    i = 0
    while f"b{i}_band_x_um" in d.files:
        prefix = f"b{i}_"
        band: dict[str, Any] = {
            "band_x_um": float(d[prefix + "band_x_um"]),
            "centers": np.asarray(d[prefix + "centers"]),
            "profile": {}, "stats": {}, "region": {}, "metrics": {},
        }
        # 新字段（pres_Mbar / log10_nele / 区域 std）回补前可能缺失：缺失则填 NaN，兼容旧缓存。
        for key in PROFILE_FIELDS:
            name = prefix + "profile_" + key
            band["profile"][key] = (np.asarray(d[name]) if name in d.files
                                    else np.full(band["centers"].size, np.nan, dtype=np.float64))
        for key in ("std_" + k for k in PROFILE_FIELDS):
            name = prefix + "stats_" + key
            band["stats"][key] = (np.asarray(d[name]) if name in d.files
                                  else np.full(band["centers"].size, np.nan, dtype=np.float64))
        count_key = prefix + "stats_count"
        band["stats"]["count"] = np.asarray(d[count_key]) if count_key in d.files else np.array([])
        for k in REGION_FIELDS:
            for m in ("vol", "arith"):
                for suffix in ("", "_std"):
                    key = f"{k}_{m}{suffix}"
                    name = prefix + "region_" + key
                    band["region"][key] = float(d[name]) if name in d.files else float("nan")
        for key in ("si_left_um", "si_right_um", "si_ref_gcc", "si_q10_um", "si_q90_um",
                    "si_size_l1090_um", "si_q10_um_yt1024", "si_q90_um_yt1024",
                    "si_size_l1090_um_yt1024", "sigma_si_ugcm2", "si_window_fraction",
                    "xc_left_um", "xc_right_um", "xa_left_um", "xa_right_um", "shock_x_um",
                    "tele_peak_eV", "dens_peak_gcc", "nele_peak_cmm3", "depo_max", "depo_integral"):
            name = prefix + "metrics_" + key
            band["metrics"][key] = float(d[name]) if name in d.files else float("nan")
        band["legacy_dens"] = np.asarray(d[prefix + "legacy_dens"])
        band["legacy_tele"] = np.asarray(d[prefix + "legacy_tele"])
        bands.append(band)
        i += 1
    return {**meta, "bands": bands}


def amr_diagnostic(path: Path, scene: str, band_x: float = 125.0) -> dict[str, Any]:
    """AMR 处理核查：叶块、格元、带选择、分箱与权重。"""
    blocks = raw_chk.read_2d_blocks(path)
    ds = raw_chk.open_yt(path)
    ba = raw_chk.band_arrays(ds, scene, band_x)
    prof, centers = raw_chk.legacy_profile(ba["band"], ba["axial_field"], defs.N_BINS)
    edges = bin_edges_from_centers(centers)
    counts = bin_stats(ba["axial_um"], ba["axial_um"], edges, ba["volume_cm3"])["count"]
    xlo, xhi = band_x - defs.BAND_HALF_UM, band_x + defs.BAND_HALF_UM
    outside = int(np.count_nonzero((ba["transverse_um"] < xlo) | (ba["transverse_um"] > xhi)))
    return {
        "scene": scene, "chk": path.name, "time_s": blocks["time_s"],
        "coordinate_system": blocks["coordinate_system"],
        "leaf_blocks": blocks["nblocks_leaf"], "leaf_cells": blocks["ncells"],
        "min_dx_um": float(blocks["dx_cm"].min() * 1.0e4),
        "max_dx_um": float(blocks["dx_cm"].max() * 1.0e4),
        "min_level": int(blocks["refine_level"].min()),
        "max_level": int(blocks["refine_level"].max()),
        "band_cells": int(ba["axial_um"].size),
        "band_cells_center_outside": outside,
        "bin_width_um": float(centers[1] - centers[0]),
        "empty_bins": int(np.count_nonzero(counts == 0)),
        "max_cells_per_bin": int(counts.max()) if counts.size else 0,
        "volume_min_cm3": float(ba["volume_cm3"].min()),
        "volume_max_cm3": float(ba["volume_cm3"].max()),
        "axial_min_um": float(ba["axial_um"].min()),
        "axial_max_um": float(ba["axial_um"].max()),
    }
