"""逐帧提取：按 (场景, chk) 并行，单帧只读一次 chk 并派生六个物理量。"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from . import config, manifest, render
from .fields import derive_fields, window_mask
from .paths import chk_paths, ensure_dirs, frame_path, manifest_path, scales_path
from txn_diag import raw_chk
from txn_diag.paths import chk_index


def sample_frame(path: Path) -> tuple[float, dict]:
    """读取一帧并截取放大窗口；返回时间与窗口内逐格数组。"""
    blocks = raw_chk.read_2d_blocks(path, variables=config.RAW_VARIABLES)
    fields = derive_fields(blocks["fields"])
    mask = window_mask(blocks)
    sample: dict[str, np.ndarray] = {
        name: np.asarray(fields[name], dtype=float)[mask] for name in config.FIELDS
    }
    sample["x_um"] = np.asarray(blocks["x_um"], dtype=float)[mask]
    sample["y_um"] = np.asarray(blocks["y_um"], dtype=float)[mask]
    return float(blocks["time_s"]), sample


def compute_scales(limit: int = 0, refresh: bool = False, *,
                   chk_root: str | Path | None = None,
                   scenes: tuple[str, ...] | None = None,
                   output_root: str | Path | None = None) -> dict:
    """抽样估计全局固定色标；已有色标文件则直接复用。"""
    path = scales_path(output_root)
    if path.is_file() and not refresh:
        return manifest.read_json(path)
    samples = []
    stride = config.COLOR_SAMPLE_STRIDE
    for scene in (scenes or config.SCENES):
        chks = chk_paths(scene, limit, chk_root)
        for i, chk in enumerate(chks):
            if i % stride != 0:
                continue
            _, sample = sample_frame(chk)
            samples.append(sample)
    scales = render.scales_from_samples(samples)
    manifest.write_json(scales, path)
    return scales


def _render_job(job: tuple[str, str, bool, dict, str | Path | None]) -> list[dict[str, Any]]:
    scene, chk_str, autoscale, scales, output_root = job
    index = chk_index(Path(chk_str))
    try:
        time_s, sample = sample_frame(Path(chk_str))
        rows = []
        for field in config.FIELDS:
            out = frame_path(scene, field, index, output_root)
            render.render_one(scene, index, time_s, sample, field,
                              scales.get(field, {}), out, autoscale=autoscale)
            rows.append({
                "scene": scene, "chk_index": index, "time_ns": f"{time_s * 1.0e9:.6f}",
                "field": field, "png": str(out.relative_to(out.parents[3])),
                "status": "ok", "error": "",
            })
        return rows
    except Exception as exc:  # 进程池边界：异常对象不可 pickle，转字符串
        error = f"{type(exc).__name__}: {exc}"[:500]
        chk_path = Path(chk_str)
        try:
            time_s = raw_chk.frame_time(chk_path)
        except Exception:
            time_s = float("nan")
        return [{
            "scene": scene, "chk_index": index, "time_ns": f"{time_s * 1.0e9:.6f}",
            "field": field, "png": "", "status": "error", "error": error,
        } for field in config.FIELDS]


def run_frames(*, limit: int = 0, workers: int = 4, autoscale: bool = False,
               refresh: bool = False, chk_root: str | Path | None = None,
               scenes: tuple[str, ...] | None = None,
               output_root: str | Path | None = None) -> list[dict[str, Any]]:
    ensure_dirs(output_root)
    scales: dict = {} if autoscale else compute_scales(
        limit=limit, refresh=refresh, chk_root=chk_root, scenes=scenes, output_root=output_root)
    jobs: list[tuple[str, str, bool, dict, str | Path | None]] = []
    for scene in (scenes or config.SCENES):
        chks = chk_paths(scene, limit, chk_root)
        print(f"[frames] {scene}: chk={len(chks)}")
        for chk in chks:
            index = chk_index(chk)
            if not refresh and all(frame_path(scene, f, index, output_root).is_file()
                                   for f in config.FIELDS):
                continue
            jobs.append((scene, str(chk), autoscale, scales, output_root))
    print(f"[frames] todo={len(jobs)} workers={workers} autoscale={autoscale}")
    rows: list[dict[str, Any]] = []
    if not jobs:
        manifest.write_manifest(rows, manifest_path(output_root))
        return rows

    if workers <= 1:
        for job in jobs:
            rows.extend(_render_job(job))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_render_job, job) for job in jobs]
            for i, future in enumerate(as_completed(futures), 1):
                rows.extend(future.result())
                if i % 20 == 0 or i == len(jobs):
                    print(f"[frames] {i}/{len(jobs)}")
    order = {name: i for i, name in enumerate(config.FIELDS)}
    rows.sort(key=lambda r: (r["scene"], r["chk_index"], order.get(r["field"], 99)))
    manifest.write_manifest(rows, manifest_path(output_root))
    n_error = sum(1 for r in rows if r["status"] != "ok")
    print(f"[frames] done png={sum(1 for r in rows if r['status'] == 'ok')} error={n_error}")
    return rows
