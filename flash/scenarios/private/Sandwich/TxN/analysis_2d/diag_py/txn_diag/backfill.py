"""回补 2D 帧缓存：pres_Mbar / log10_nele / dens_poly 剖面与全部区域标准差。

不重跑 yt create_profile（644 帧代价过高），改用 output_pro 的 read_2d_blocks
读叶块，按与 extract_frame 相同的 ±5 µm 选带与相同分箱中心重算新增字段，
保留原 npz 中的全部旧 key。

运行（在 diag_py 目录）：
    python -m txn_diag.backfill --workers 4
    python -m txn_diag.backfill --smoke          # 每场景仅 2 帧
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from . import bands, definitions as defs, raw_chk
from .paths import CACHE_DIR, SCENES, chk_index, frame_cache_path, list_chk, scene_chk_dir

FIELDS_TO_ADD = ("pres_Mbar", "log10_nele", "dens_poly")
BACK_VARS = ("dens", "ye", "sumy", "tele", "tion", "targ", "poly", "pres")


def enrich_one(cache_path: Path, chk_path: Path, scene: str) -> dict[str, Any]:
    """回补单帧；返回统计信息（不返回大数组，便于进程池 pickle）。"""
    blocks = raw_chk.read_2d_blocks(chk_path, variables=BACK_VARS)
    ds = raw_chk.open_yt(chk_path)
    fields = {k: np.asarray(v, dtype=np.float64) for k, v in blocks["fields"].items()}
    derived = raw_chk.derive_cells(fields)
    x = np.asarray(blocks["x_um"], dtype=np.float64)
    y = np.asarray(blocks["y_um"], dtype=np.float64)
    vol = np.asarray(blocks["volume_cm3"], dtype=np.float64)

    with np.load(cache_path, allow_pickle=False) as src:
        payload = {k: src[k] for k in src.files}
    meta = json.loads(str(payload["meta"]))
    if meta.get("scene") != scene:
        raise ValueError(f"scene mismatch: {cache_path} {meta.get('scene')} != {scene}")

    for i, x0 in enumerate(defs.BANDS_UM):
        in_band = np.abs(x - x0) <= defs.BAND_HALF_UM
        ba = {"axial_um": y[in_band], "volume_cm3": vol[in_band]}
        ba.update({k: v[in_band] for k, v in fields.items()})
        bd = {k: v[in_band] for k, v in derived.items()}

        centers = np.asarray(payload[f"b{i}_centers"], dtype=np.float64)
        edges = bands.bin_edges_from_centers(centers)
        for key in FIELDS_TO_ADD:
            stat = bands.bin_stats(ba["axial_um"], bd[key], edges, ba["volume_cm3"])
            payload[f"b{i}_profile_{key}"] = stat["mean"]
            payload[f"b{i}_stats_std_{key}"] = stat["std"]

        si_l = float(payload[f"b{i}_metrics_si_left_um"])
        si_r = float(payload[f"b{i}_metrics_si_right_um"])
        region = bands._region_stats(ba, bd, si_l, si_r)
        for key, value in region.items():
            payload[f"b{i}_region_{key}"] = np.asarray(value)

        win = np.abs(ba["axial_um"]) <= defs.SIZE_WINDOW_HALF_UM
        q10, q90, size_l1090 = bands.mass_quantile_edges(
            ba["axial_um"][win], bd["dens_targ"][win], ba["volume_cm3"][win])
        mass_all = float(np.sum(bd["dens_targ"] * ba["volume_cm3"]))
        mass_win = float(np.sum(bd["dens_targ"][win] * ba["volume_cm3"][win]))
        payload[f"b{i}_metrics_si_q10_um"] = q10
        payload[f"b{i}_metrics_si_q90_um"] = q90
        payload[f"b{i}_metrics_si_size_l1090_um"] = size_l1090
        payload[f"b{i}_metrics_sigma_si_ugcm2"] = bands.sigma_si_ugcm2(
            ba["axial_um"][win], bd["dens_targ"][win], ba["volume_cm3"][win],
            area_cm2=bands.band_area_cm2(scene, x0))
        payload[f"b{i}_metrics_si_window_fraction"] = (
            mass_win / mass_all if mass_all > 0 else float("nan"))
        yt_prof = bands.read_yt_profile(ds, x0)
        dx_yt = float(yt_prof["centers"][1] - yt_prof["centers"][0])
        q10_yt, q90_yt, size_yt = bands.mass_quantile_edges(
            yt_prof["centers"], yt_prof["dens_targ"],
            np.full_like(yt_prof["centers"], dx_yt))
        payload[f"b{i}_metrics_si_q10_um_yt1024"] = q10_yt
        payload[f"b{i}_metrics_si_q90_um_yt1024"] = q90_yt
        payload[f"b{i}_metrics_si_size_l1090_um_yt1024"] = size_yt
        payload.pop(f"b{i}_metrics_si_size_um", None)

    payload["sigma_si_area_v2_done"] = np.array(1, dtype=np.int8)
    np.savez_compressed(cache_path, **payload)
    return {"scene": scene, "chk": chk_path.name, "cells": int(x.size)}


def _has_new_fields(cache: Path) -> bool:
    with np.load(cache, allow_pickle=False) as d:
        files = set(d.files)
    return ("sigma_si_area_v2_done" in files
            and all(f"b{i}_profile_{key}" in files
                for i in range(len(defs.BANDS_UM)) for key in FIELDS_TO_ADD)
            and all(f"b{i}_metrics_si_size_l1090_um" in files
                    and f"b{i}_metrics_si_size_l1090_um_yt1024" in files
                    and f"b{i}_metrics_si_size_um" not in files
                    for i in range(len(defs.BANDS_UM))))


def _job(job: tuple[str, str, str]) -> dict[str, Any]:
    cache_str, chk_str, scene = job
    try:
        return enrich_one(Path(cache_str), Path(chk_str), scene)
    except Exception as exc:
        return {"scene": scene, "chk": Path(chk_str).name,
                "error": f"{type(exc).__name__}: {exc}"[:600]}


def run(*, scenes: tuple[str, ...] = SCENES, n_bins: int = defs.N_BINS,
        workers: int = 4, limit: int = 0, refresh: bool = False) -> dict[str, Any]:
    jobs: list[tuple[str, str, str]] = []
    for scene in scenes:
        chks = list_chk(scene_chk_dir(scene), limit)
        for chk in chks:
            cache = frame_cache_path(scene, chk_index(chk), n_bins)
            if not cache.is_file():
                continue
            if not refresh and _has_new_fields(cache):
                continue
            jobs.append((str(cache), str(chk), scene))
    print(f"[backfill] jobs={len(jobs)} scenes={len(scenes)} bins={n_bins} workers={workers}")

    done: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if workers <= 1:
        for job in jobs:
            r = _job(job)
            done.append(r)
            if "error" in r:
                errors.append(r)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_job, job) for job in jobs]
            for i, fut in enumerate(as_completed(futures), 1):
                r = fut.result()
                done.append(r)
                if "error" in r:
                    errors.append(r)
                if i % 25 == 0 or i == len(jobs):
                    print(f"  {i}/{len(jobs)} done, errors={len(errors)}")
    print(f"[backfill] finished={len(done)} errors={len(errors)}")
    return {"jobs": jobs, "done": done, "errors": errors}


def verify_one(scene: str = SCENES[0], n_bins: int = defs.N_BINS) -> dict[str, Any]:
    """抽查一帧：直接重算 b1 的 pres/log10_nele 区域均值与缓存对比。"""
    chks = list_chk(scene_chk_dir(scene))
    chk = chks[len(chks) // 2]
    cache = frame_cache_path(scene, chk_index(chk), n_bins)
    blocks = raw_chk.read_2d_blocks(chk, variables=BACK_VARS)
    fields = {k: np.asarray(v, dtype=np.float64) for k, v in blocks["fields"].items()}
    derived = raw_chk.derive_cells(fields)
    x = np.asarray(blocks["x_um"])
    y = np.asarray(blocks["y_um"])
    vol = np.asarray(blocks["volume_cm3"])
    with np.load(cache, allow_pickle=False) as d:
        loaded = {k: d[k] for k in d.files}

    out: dict[str, Any] = {"scene": scene, "chk": chk.name}
    for i, x0 in enumerate(defs.BANDS_UM):
        m = np.abs(x - x0) <= defs.BAND_HALF_UM
        ba = {"axial_um": y[m], "volume_cm3": vol[m]}
        ba.update({k: v[m] for k, v in fields.items()})
        bd = {k: v[m] for k, v in derived.items()}
        si_l = float(loaded[f"b{i}_metrics_si_left_um"])
        si_r = float(loaded[f"b{i}_metrics_si_right_um"])
        reg = bands._region_stats(ba, bd, si_l, si_r)
        for key in ("pres_Mbar_vol", "log10_nele_vol", "dens_targ_vol", "dens_targ_vol_std"):
            cached = float(loaded[f"b{i}_region_{key}"])
            out[f"b{i}_{key}"] = {"cached": cached, "recomputed": reg[key]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--n-bins", type=int, default=defs.N_BINS)
    ap.add_argument("--scene", action="append", dest="scenes", help="只处理指定场景（可重复）")
    ap.add_argument("--limit", type=int, default=0, help="每场景只处理前 N 帧")
    ap.add_argument("--smoke", action="store_true", help="每场景只处理 2 帧")
    ap.add_argument("--refresh", action="store_true", help="即使已有新字段也重算")
    ap.add_argument("--verify", action="store_true", help="只做数值抽查，不写缓存")
    args = ap.parse_args()
    scenes = tuple(args.scenes) if args.scenes else SCENES
    if args.verify:
        print(json.dumps(verify_one(scenes[0], args.n_bins), ensure_ascii=False, indent=2))
        return
    run(scenes=scenes, n_bins=args.n_bins, workers=args.workers,
        limit=2 if args.smoke else args.limit, refresh=args.refresh)


if __name__ == "__main__":
    main()
