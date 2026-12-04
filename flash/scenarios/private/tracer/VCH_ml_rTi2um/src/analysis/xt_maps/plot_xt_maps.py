# -*- coding: utf-8 -*-
"""VCH_ml_rTi2um 物理量 x-t 彩图：x=位置(um, 线性), y=时间(ns, 线性), color=物理量。

复用 tracer_io 的 AMR 叶块读取与派生量；先并行构建 x-t 场缓存 (.npz)，
再用 pcolormesh + 真实时间坐标逐量出图。不覆盖既有 figures/ 线图。
"""
from __future__ import annotations

import argparse
import csv
import multiprocessing as mp
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
sys.path.insert(0, str(ANALYSIS))

import tracer_io  # noqa: E402

DEFAULT_RUN = (tracer_io.SCEN / "flash_output" / "outputfiles" / "run_hpc_1p6ns")
CACHE = HERE / "data" / "xt_fields.npz"
FIG_DIR = HERE / "figures"
SERIES_CSV = ANALYSIS / "data" / "tracer_series_ext.csv"

# log_scale=True 表示对数颜色映射；压力系列（pres/pele/pion/prad）统一 LogNorm
QUANTITY_LOG = {
    "dens": True, "dens_tar": True, "nele": True, "tele_eV": True,
    "tion_eV": False, "trad_eV": False,
    "pres_Mbar": True, "pele_Mbar": True, "pion_Mbar": True, "prad_Mbar": True,
    "rho_eele": True, "rho_eion": True, "rho_erad": True,
    "rho_eint": True, "rho_ener": True,
    "zbar": False, "width_um": False,
}
LABELS = {
    "dens": r"Mass density $\rho$ [g/cm$^3$]",
    "dens_tar": r"Tracer max $\rho\cdot Y$ [g/cm$^3$]",
    "nele": r"Electron density $n_e$ [cm$^{-3}$]",
    "tele_eV": r"Electron temperature $T_e$ [eV]",
    "tion_eV": r"Ion temperature $T_i$ [eV]",
    "trad_eV": r"Radiation temperature $T_r$ [eV]",
    "pres_Mbar": r"Total pressure $p$ [Mbar]",
    "pele_Mbar": r"Electron pressure $p_e$ [Mbar]",
    "pion_Mbar": r"Ion pressure $p_i$ [Mbar]",
    "prad_Mbar": r"Radiation pressure $p_r$ [Mbar]",
    "rho_eele": r"Electron energy density $\rho e_e$ [erg/cm$^3$]",
    "rho_eion": r"Ion energy density $\rho e_i$ [erg/cm$^3$]",
    "rho_erad": r"Radiation energy density $\rho e_r$ [erg/cm$^3$]",
    "rho_eint": r"Internal energy density $\rho e_{int}$ [erg/cm$^3$]",
    "rho_ener": r"Total energy density $\rho e$ [erg/cm$^3$]",
    "zbar": r"Mean ionization $\bar{Z}$",
    "width_um": r"Tracer FWHM width [µm]",
}

# 多进程 worker 的全局配置（fork/spawn 均可 pickle 的简单类型）
_X_GRID = None
_X_RANGE = None


def _init_worker(x_grid: np.ndarray) -> None:
    global _X_GRID
    _X_GRID = x_grid


def _interp_to_grid(x_src: np.ndarray, values: np.ndarray,
                    grid: np.ndarray) -> np.ndarray:
    """把 AMR 叶块逐格场插值到统一 x 网格；网格外填 nan。"""
    if x_src.size == 0:
        return np.full(grid.shape, np.nan)
    order = np.argsort(x_src, kind="stable")
    xs, vs = x_src[order], values[order]
    return np.interp(grid, xs, vs, left=np.nan, right=np.nan)


def _frame_worker(pstr: str) -> dict:
    """单帧 → 所有物理量的 1D 插值场 + 时间；只读 chk。"""
    fr = tracer_io.read_frame(Path(pstr))
    d = tracer_io.derived(fr)
    x = fr["x"]
    grid = _X_GRID
    out = {"t_ns": fr["time"] * 1e9}
    out["dens"] = _interp_to_grid(x, fr["dens"], grid)
    out["nele"] = _interp_to_grid(x, d["nele"], grid)
    out["tele_eV"] = _interp_to_grid(x, d["tele_eV"], grid)
    out["tion_eV"] = _interp_to_grid(x, d["tion_eV"], grid)
    out["trad_eV"] = _interp_to_grid(x, d["trad_eV"], grid)
    out["pres_Mbar"] = _interp_to_grid(x, d["pres_Mbar"], grid)
    out["pele_Mbar"] = _interp_to_grid(x, d["pele_Mbar"], grid)
    out["pion_Mbar"] = _interp_to_grid(x, d["pion_Mbar"], grid)
    out["prad_Mbar"] = _interp_to_grid(x, d["prad_Mbar"], grid)
    for e in tracer_io.ENERGY_VARS:
        out[f"rho_{e}"] = _interp_to_grid(x, d[f"rho_{e}"], grid)
    out["zbar"] = _interp_to_grid(x, d["zbar"], grid)
    # dens_tar：五个 tar 逐格取 max(dens*tarX)，非示踪区为 0
    dtar = np.zeros_like(x)
    for tar in tracer_io.TARGETS:
        dtar = np.maximum(dtar, d[f"dens_{tar}"])
    out["dens_tar"] = _interp_to_grid(x, dtar, grid)
    return out


def _width_fields(t_ns: np.ndarray, x_grid: np.ndarray) -> np.ndarray:
    """width_um：用 long CSV 的 [xl,xr,width] 在窗口内填值，窗口外 nan。"""
    fields = np.full((len(t_ns), len(x_grid)), np.nan)
    csv_rows: dict[float, list[tuple[float, float, float]]] = {}
    with SERIES_CSV.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            t = float(r["t_ns"])
            csv_rows.setdefault(round(t, 6), []).append(
                (float(r["xl_um"]), float(r["xr_um"]), float(r["width_um"])))
    for i, t in enumerate(t_ns):
        windows = csv_rows.get(round(t, 6))
        if not windows:
            continue
        for xl, xr, w in windows:
            if not (np.isfinite(xl) and np.isfinite(xr) and np.isfinite(w)):
                continue
            m = (x_grid >= xl) & (x_grid <= xr)
            fields[i, m] = w
    return fields


def build_cache(run_dir: Path, x_range: tuple[float, float],
                n_x: int, workers: int) -> Path:
    files = sorted(run_dir.glob("*hdf5_chk_*"))
    if not files:
        raise RuntimeError(f"未找到 chk: {run_dir}")
    x_grid = np.linspace(x_range[0], x_range[1], n_x)
    print(f"[build] {len(files)} chk, x_grid={n_x} @ {x_range}, workers={workers}",
          flush=True)
    with mp.Pool(workers, initializer=_init_worker, initargs=(x_grid,)) as pool:
        rows = pool.map(_frame_worker, [str(p) for p in files], chunksize=2)
    rows.sort(key=lambda r: r["t_ns"])
    t_ns = np.array([r["t_ns"] for r in rows])
    # width_um 不从 chk 读，稍后由 long CSV 的半高窗口生成
    fields = {q: np.vstack([r[q] for r in rows])
              for q in QUANTITY_LOG if q != "width_um"}
    fields["width_um"] = _width_fields(t_ns, x_grid)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE, t_ns=t_ns, x_grid=x_grid, **fields)
    print(f"[build] cache → {CACHE} ({CACHE.stat().st_size} bytes)", flush=True)
    return CACHE


def _t_edges(t_ns: np.ndarray) -> np.ndarray:
    """由逐帧时间中心生成 pcolormesh 的时间边界（非均匀时间正确）。"""
    if len(t_ns) < 2:
        dt = 1e-3
        return np.array([t_ns[0] - dt / 2, t_ns[0] + dt / 2])
    mid = (t_ns[:-1] + t_ns[1:]) / 2
    return np.concatenate([[t_ns[0] - (mid[0] - t_ns[0])], mid,
                           [t_ns[-1] + (t_ns[-1] - mid[-1])]])


def _load_tar2_edges() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """从 ext CSV 读 tar2 每帧的 (t_ns, xl_um, xr_um) 动态半高边界。"""
    ts, xls, xrs = [], [], []
    with SERIES_CSV.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["tar"] != "tar2":
                continue
            t, xl, xr = float(r["t_ns"]), float(r["xl_um"]), float(r["xr_um"])
            if np.isfinite(t) and np.isfinite(xl) and np.isfinite(xr):
                ts.append(t)
                xls.append(xl)
                xrs.append(xr)
    order = np.argsort(ts)
    return (np.asarray(ts)[order], np.asarray(xls)[order],
            np.asarray(xrs)[order])


def _setup_style() -> None:
    plt.rcParams.update({
        "font.size": 18, "axes.titlesize": 21, "axes.labelsize": 19,
        "xtick.labelsize": 17, "ytick.labelsize": 17,
        "axes.linewidth": 1.8, "figure.dpi": 120, "savefig.dpi": 200,
        "font.family": "DejaVu Sans",
    })


def plot_one(matrix: np.ndarray, t_ns: np.ndarray, x_grid: np.ndarray,
             quantity: str, out_path: Path) -> Path:
    _setup_style()
    log_scale = QUANTITY_LOG[quantity]
    values = np.asarray(matrix, dtype=float)
    finite = values[np.isfinite(values)]
    fig, ax = plt.subplots(figsize=(11, 7))
    if log_scale:
        positive = finite[finite > 0]
        if positive.size:
            vmin, vmax = np.percentile(positive, [2, 98])
            vmin = max(vmin, positive.min())
            norm = matplotlib.colors.LogNorm(vmin=vmin, vmax=vmax)
        else:
            norm = None
        cmap = "viridis"
    else:
        if finite.size:
            vmin, vmax = np.percentile(finite, [2, 98])
            norm = matplotlib.colors.Normalize(vmin=vmin, vmax=vmax)
        else:
            norm = None
        cmap = "plasma"
    t_edges = _t_edges(t_ns)
    x_mid = (x_grid[:-1] + x_grid[1:]) / 2
    x_edges = np.concatenate([
        [x_grid[0] - (x_mid[0] - x_grid[0])], x_mid,
        [x_grid[-1] + (x_grid[-1] - x_mid[-1])],
    ])
    mesh = ax.pcolormesh(x_edges, t_edges, np.ma.masked_invalid(values),
                         cmap=cmap, norm=norm, shading="flat")
    ax.set_xscale("linear")
    ax.set_yscale("linear")
    ax.set_xlabel(r"Position $x$ [µm]")
    ax.set_ylabel("Time [ns]")
    ax.set_title(f"VCH_ml_rTi2um: {LABELS[quantity]}")
    # ★ 动态 tar2 边界：每帧 dens*tar2 的左右半高（来自 ext CSV），非固定 2.0/2.1
    tl, xl, xr = _load_tar2_edges()
    if tl.size:
        m = tl <= t_ns.max() + 1e-6
        tl, xl, xr = tl[m], xl[m], xr[m]
        ax.plot(xl, tl, color="white", ls="--", lw=2.0,
                label="tar2 left (FWHM, dens*tar2)")
        ax.plot(xr, tl, color="black", ls="--", lw=1.8,
                label="tar2 right (FWHM, dens*tar2)")
        ax.legend(loc="upper right", fontsize=13, framealpha=0.85)
    cbar = fig.colorbar(mesh, ax=ax)
    cbar.set_label(LABELS[quantity])
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    print(f"  {out_path.name} ({'LogNorm' if log_scale else 'Normalize'})")
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    ap.add_argument("--x-range", type=float, nargs=2, default=[-400.0, 100.0],
                    metavar=("XMIN", "XMAX"),
                    help="默认仿真全域 [-0.04,0.01] cm → [-400,100] µm")
    ap.add_argument("--nx", type=int, default=8192,
                    help="全域 500 µm / 8192 ≈ 0.061 µm/点，足以分辨 0.1 µm 薄层")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args()

    if args.rebuild or not CACHE.exists():
        build_cache(args.run_dir, tuple(args.x_range), args.nx, args.workers)
    with np.load(CACHE) as z:
        t_ns = z["t_ns"]
        x_grid = z["x_grid"]
        print(f"[load] {len(t_ns)} frames, {len(x_grid)} x points, "
              f"t=[{t_ns.min():.4g},{t_ns.max():.4g}] ns")
        for q in QUANTITY_LOG:
            plot_one(z[q], t_ns, x_grid, q,
                     FIG_DIR / f"fig_{q}_xt.png")
    print(f"11 张 x-t 彩图 → {FIG_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
