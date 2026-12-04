# -*- coding: utf-8 -*-
"""AMR 叶块读取、去重与固定网格保守重映射。"""
from __future__ import annotations

import multiprocessing as mp
from pathlib import Path

import h5py
import numpy as np

from closure_config import (AVERAGE_VARS, CONSERVATIVE_VARS, DATA_DIR,
                            NX_DEFAULT, RUN_DIR, STATE_CACHE, X_RANGE_UM)

_G = None


def _init_grid(x_grid: np.ndarray) -> None:
    global _G
    _G = x_grid


def read_leaf_state(p: Path) -> dict:
    """读单帧叶块，返回 x[cm], dx[cm], block, level 和逐格变量。"""
    with h5py.File(p, "r") as f:
        names = [str(n).strip("[]b' ").strip()
                 for n in f["unknown names"][()]]
        present = [v for v in set(CONSERVATIVE_VARS + AVERAGE_VARS)
                   if v in names]
        leaf = np.asarray(f["node type"]).ravel() == 1
        coords = np.asarray(f["coordinates"])[:, 0][leaf]
        bsize = np.asarray(f["block size"])[:, 0][leaf]
        block = np.flatnonzero(leaf)
        if "level" in f:
            level = np.asarray(f["level"]).ravel()[leaf]
        else:
            level = np.zeros_like(block)
        nx = None
        data = {}
        for v in present:
            d = np.asarray(f[v])[leaf]
            if nx is None:
                nx = d.shape[-1]
            data[v] = d.reshape(-1).astype(np.float64)
        t = float("nan")
        for r in f["real scalars"][()]:
            nm = r["name"]
            nm = nm.decode().strip() if isinstance(nm, bytes) else str(nm).strip()
            if nm == "time":
                t = float(r["value"])
                break

    xs = np.concatenate([
        coords[i] + bsize[i] / nx * (np.arange(nx) + 0.5)
        for i in range(len(coords))
    ])
    dx = np.concatenate([
        np.full(nx, bsize[i] / nx) for i in range(len(coords))
    ])
    bid = np.concatenate([np.full(nx, block[i]) for i in range(len(coords))])
    lev = np.concatenate([np.full(nx, level[i]) for i in range(len(coords))])
    order = np.argsort(xs, kind="stable")
    xs, dx, bid, lev = xs[order], dx[order], bid[order], lev[order]
    for v in present:
        data[v] = data[v][order]

    # 按坐标去重：重叠边界单元保留 dx 更小者（更细叶块）
    tol = 1e-12
    keep = np.ones(xs.size, dtype=bool)
    for i in range(1, xs.size):
        if abs(xs[i] - xs[i - 1]) <= tol:
            if dx[i] < dx[i - 1]:
                keep[i - 1] = False
            else:
                keep[i] = False
    xs, dx, bid, lev = xs[keep], dx[keep], bid[keep], lev[keep]
    for v in list(data):
        data[v] = data[v][keep]
    data.update({"x": xs, "dx": dx, "block": bid.astype(float),
                 "level": lev.astype(float), "time": t})
    return data


def _worker(pstr: str) -> dict:
    st = read_leaf_state(Path(pstr))
    xg = _G
    edges = np.concatenate([
        [xg[0] - (xg[1] - xg[0]) / 2],
        (xg[:-1] + xg[1:]) / 2,
        [xg[-1] + (xg[-1] - xg[-2]) / 2],
    ])
    xe0, xe1 = st["x"] - st["dx"] / 2, st["x"] + st["dx"] / 2
    out = {"t_ns": st["time"] * 1e9, "x_grid": xg}
    target_dx = np.diff(edges)
    src_w = st["dx"]
    overlap = np.maximum(0.0, np.minimum(xe1[:, None], edges[None, 1:])
                         - np.maximum(xe0[:, None], edges[None, :-1]))
    denom = overlap.sum(axis=0)
    for v in set(CONSERVATIVE_VARS + AVERAGE_VARS):
        if v not in st:
            continue
        if v in CONSERVATIVE_VARS:
            num = (st[v][:, None] * overlap).sum(axis=0)
            out[v] = np.divide(num, target_dx, out=np.full_like(num, np.nan),
                               where=denom > 0)
        else:
            num = (st[v][:, None] * overlap).sum(axis=0)
            out[v] = np.divide(num, denom, out=np.full_like(num, np.nan),
                               where=denom > 0)
    return out


def build_state_cache(run_dir: Path = RUN_DIR, nx: int = NX_DEFAULT,
                      workers: int = 8, rebuild: bool = False) -> Path:
    x_grid = np.linspace(X_RANGE_UM[0], X_RANGE_UM[1], nx) * 1e-4  # cm
    files = sorted(run_dir.glob("*hdf5_chk_*"))
    if not files:
        raise RuntimeError(f"未找到 chk: {run_dir}")
    if STATE_CACHE.exists() and not rebuild:
        return STATE_CACHE
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with mp.Pool(workers, initializer=_init_grid, initargs=(x_grid,)) as pool:
        rows = pool.map(_worker, [str(p) for p in files], chunksize=2)
    rows.sort(key=lambda r: r["t_ns"])
    keys = sorted(k for k in rows[0] if k not in ("t_ns", "x_grid"))
    arrays = {"t_ns": np.array([r["t_ns"] for r in rows]),
              "x_grid_cm": x_grid}
    for k in keys:
        arrays[k] = np.vstack([r[k] for r in rows])
    np.savez_compressed(STATE_CACHE, **arrays)
    print(f"[cache] {len(rows)} frames × {nx} → {STATE_CACHE}")
    return STATE_CACHE


def load_state_cache() -> dict:
    with np.load(STATE_CACHE) as z:
        return {k: z[k] for k in z.files}
