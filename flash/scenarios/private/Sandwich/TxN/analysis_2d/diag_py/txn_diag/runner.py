"""全量实时读取编排：并行、分片缓存、断点续跑与冒烟开关。"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from . import bands, definitions as defs, metrics
from .paths import (SCENES, chk_index, ensure_output_dirs, frame_cache_path,
                    list_chk, scene_chk_dir)

SMOKE_1D_FRAMES = 6
SMOKE_2D_FRAMES = 3
SMOKE_N_BINS = 201


def _extract_one(job: tuple[str, str, int, bool]) -> dict[str, Any]:
    scene, chk_str, n_bins, refresh = job
    path = Path(chk_str)
    try:
        data = bands.extract_frame(path, scene, n_bins=n_bins, refresh=refresh)
        return {"scene": scene, "chk_index": chk_index(path), "time_s": float(data["time_s"])}
    except Exception as exc:
        # yt 的异常对象不可 pickle，转成字符串避免击穿进程池
        return {"scene": scene, "chk_index": chk_index(path),
                "error": f"{type(exc).__name__}: {exc}"[:500]}


def extract_scene(scene: str, *, limit: int = 0, n_bins: int = defs.N_BINS,
                  workers: int = 4, refresh: bool = False) -> list[dict[str, Any]]:
    chks = list_chk(scene_chk_dir(scene), limit)
    jobs = []
    for p in chks:
        cache = frame_cache_path(scene, chk_index(p), n_bins)
        if cache.is_file() and not refresh:
            continue
        jobs.append((scene, str(p), n_bins, refresh))
    print(f"[2d] {scene}: chk={len(chks)} todo={len(jobs)}")
    done: list[dict[str, Any]] = []
    if not jobs:
        return done
    if workers <= 1:
        for job in jobs:
            done.append(_extract_one(job))
            if len(done) % 20 == 0:
                print(f"  {scene}: {len(done)}/{len(jobs)}")
        return done
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_extract_one, job) for job in jobs]
        for i, fut in enumerate(as_completed(futures), 1):
            done.append(fut.result())
            if i % 20 == 0 or i == len(jobs):
                print(f"  {scene}: {i}/{len(jobs)}")
    return done


def build_all(*, smoke: bool = False, workers: int = 4, n_bins: int | None = None,
              refresh: bool = False, with_tables: bool = True) -> dict[str, Any]:
    ensure_output_dirs()
    bins = n_bins or (SMOKE_N_BINS if smoke else defs.N_BINS)
    n1 = SMOKE_1D_FRAMES if smoke else 0
    n2 = SMOKE_2D_FRAMES if smoke else 0
    print(f"[run] mode={'smoke' if smoke else 'full'} n_bins={bins} workers={workers}")

    one = metrics.build_1d_series(limit=n1, workers=workers, refresh=refresh)
    metrics.finalize_1d_shock(one, limit=n1)
    print(f"[1d] frames={len(one['time_ns'])}")

    for scene in SCENES:
        extract_scene(scene, limit=n2, n_bins=bins, workers=workers, refresh=refresh)

    result: dict[str, Any] = {"n_bins": bins, "one_d_frames": len(one["time_ns"])}
    if with_tables:
        result["tables"] = metrics.build_comparison_tables(bins, one_d_limit=n1)
        result["amr_table"] = metrics.amr_diagnostic_table(
            frames_per_scene=1 if smoke else 3)
    return result
