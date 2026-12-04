"""VTi_oldstyle exact-clone 输出分析。

数据读取统一走 ``flash.output_pro.loader.FlashDataLoader`` 的 yt 提取路径
(``extraction_mode="yt"``)，只取叶子块；不再用裸 h5py 自行拼 AMR 块作为物理对照主路径。
"""
from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import exact_builder as eb

SPECIES = ("cham", "samp", "shld", "targ")
OLD_TS = {1: "20260331_205557", 2: "20260331_215819", 3: "20260331_231147"}
PLT_GLOB = "lasslab_hdf5_plt_cnt_*"


def log(msg: str, level: str = "INFO") -> None:
    tag = {"INFO": "[i]", "OK": "[OK]", "WARN": "[!]", "ERROR": "[X]"}.get(level, "[i]")
    print(f"  {tag} {msg}")


def require_yt() -> str:
    try:
        import yt  # noqa: F401
    except ImportError as exc:  # pragma: no cover - 环境依赖
        raise RuntimeError("当前 Python 环境缺少 yt；请先在 WSL/项目 venv 中安装 yt") from exc
    return getattr(yt, "__version__", "unknown")


def old_src(depth: int) -> Path:
    root = eb.old_input_root()
    tag = f"ReDo042sp_CH042sp{depth}um8.00e-02"
    ts = OLD_TS[depth]
    case = root / tag / f"{tag}2026" / f"hdf5files_{ts}" / f"src_{ts}"
    if not case.is_dir():
        cands = sorted((root / tag / f"{tag}2026").glob("hdf5files_*/src_*"))
        if cands:
            case = cands[-1]
    return case


def frame_index(path: Path) -> int:
    try:
        return int(path.name.rsplit("_", 1)[-1])
    except ValueError:
        return -1


def _frames(root: Path) -> List[Path]:
    files = sorted(root.glob(PLT_GLOB), key=frame_index)
    return [f for f in files if "forced" not in f.name and "rst" not in f.name]


def load_frame(path: Path) -> Dict:
    """用 output_pro + yt 读取一帧叶子块数据。"""
    from flash.output_pro.loader import FlashDataLoader

    c = FlashDataLoader(str(path)).load(compute_derived=False, extraction_mode="yt")
    x = np.asarray(c.x, dtype=np.float64).ravel() * 1e4       # cm -> um
    dens = np.asarray(c.data["dens"], dtype=np.float64).ravel()
    order = np.argsort(x)
    x, dens = x[order], dens[order]
    rec: Dict = {
        "file": path.name,
        "t": float(c.simulation_time),
        "x": x,
        "dens": dens,
        "dens_max": float(dens.max()) if dens.size else float("nan"),
    }
    for sp in SPECIES:
        if sp not in c.data:
            continue
        frac = np.asarray(c.data[sp], dtype=np.float64).ravel()[order]
        rec[sp] = frac
        mask = frac > 0.5
        if mask.any():
            rec[f"{sp}_x0"] = float(x[mask].min())
            rec[f"{sp}_x1"] = float(x[mask].max())
    if "targ" in rec:
        w = rec["targ"] * dens
        s = w.sum()
        if s > 0:
            rec["targ_xc"] = float((x * w).sum() / s)
    if "pres" in c.data and "shld" in rec:
        pres = np.asarray(c.data["pres"], dtype=np.float64).ravel()[order]
        m = rec["shld"] > 0.5
        if m.any():
            rec["pres_shld"] = float(np.median(pres[m]))
    return rec


def load_series(root: Path, workers: int = 4) -> List[Dict]:
    require_yt()
    files = _frames(root)
    if not files:
        log(f"未找到 plt 帧: {root}", "WARN")
        return []
    workers = max(1, min(workers, len(files)))
    rows: List[Optional[Dict]] = [None] * len(files)
    if workers == 1:
        for i, f in enumerate(files):
            rows[i] = load_frame(f)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(load_frame, f): i for i, f in enumerate(files)}
            for fut in as_completed(futs):
                i = futs[fut]
                try:
                    rows[i] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    log(f"跳过 {files[i].name}: {type(exc).__name__}: {exc}", "WARN")
    out = [r for r in rows if r is not None]
    out.sort(key=lambda r: r["t"])
    log(f"yt 读取 {len(out)} 帧: {root}", "OK")
    return out


def _col(rows: List[Dict], key: str) -> np.ndarray:
    return np.array([r.get(key, np.nan) for r in rows], dtype=np.float64)


def _setup_style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 18,
        "axes.titlesize": 20, "axes.labelsize": 18,
        "xtick.labelsize": 16, "ytick.labelsize": 16,
        "axes.linewidth": 1.8, "figure.constrained_layout.use": True,
    })


def plot_density_timespace(rows: List[Dict], save_path: Path) -> None:
    if len(rows) < 2:
        return
    _setup_style()
    xmin = min(r["x"].min() for r in rows)
    xmax = max(r["x"].max() for r in rows)
    xg = np.linspace(xmin, xmax, 3000)
    field = np.empty((len(rows), xg.size), dtype=np.float64)
    for i, r in enumerate(rows):
        field[i] = np.interp(xg, r["x"], r["dens"], left=np.nan, right=np.nan)
    t = np.array([r["t"] for r in rows]) * 1e9
    X, T = np.meshgrid(xg, t)
    fig, ax = plt.subplots(figsize=(12, 6))
    pc = ax.pcolormesh(X, T, np.log10(np.maximum(field, 1e-30)), shading="auto", cmap="viridis")
    fig.colorbar(pc, ax=ax, label=r"$\log_{10}\rho$ [g/cm$^3$]")
    ax.set(xlabel=r"x [$\mu$m]", ylabel="t [ns]", title="Exact-clone density x-t map (yt leaf blocks)")
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=180)
    plt.close(fig)
    log(f"{save_path.name} ✓", "OK")


def plot_profiles(old: List[Dict], new: List[Dict], save_path: Path,
                  times_ns: Tuple[float, ...] = (0.4, 0.8, 1.2, 1.6)) -> None:
    if not old or not new:
        return
    _setup_style()
    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    for target in times_ns:
        for rows, ls, tag in ((old, "-", "old"), (new, "--", "exact")):
            ts = _col(rows, "t") * 1e9
            i = int(np.argmin(np.abs(ts - target)))
            r = rows[i]
            for ax, lim in ((axes[0], None), (axes[1], (-5, 20))):
                ax.semilogy(r["x"], r["dens"], ls, lw=2.2,
                            label=f"{tag} t={ts[i]:.2f} ns" if ax is axes[0] else None)
                ax.set(xlabel=r"x [$\mu$m]", ylabel=r"$\rho$ [g/cm$^3$]")
                if lim:
                    ax.set_xlim(lim)
    axes[0].legend(fontsize=12, ncol=2)
    axes[0].set_title("Full domain")
    axes[1].set_title(r"Zoom x = [-5, 20] $\mu$m")
    fig.suptitle("2 um density profiles: old vs exact clone", fontweight="bold")
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=200)
    plt.close(fig)
    log(f"{save_path.name} ✓", "OK")


def plot_series(old: List[Dict], new: List[Dict], save_path: Path) -> None:
    _setup_style()
    panels = [
        ("targ_xc", "Ti centroid [um]"),
        ("targ_x1", "Ti right edge [um]"),
        ("shld_x1", "V shield right edge [um]"),
        ("samp_x1", "CH front edge [um]"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    for ax, (key, ylab) in zip(axes.ravel(), panels):
        for rows, ls, tag in ((old, "-", "old"), (new, "--", "exact")):
            t = _col(rows, "t") * 1e9
            y = _col(rows, key)
            m = np.isfinite(t) & np.isfinite(y)
            ax.plot(t[m], y[m], ls, lw=2.2, label=tag)
        ax.set(xlabel="t [ns]", ylabel=ylab, title=key)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=12)
    fig.suptitle("2 um scalar history: old vs exact clone", fontweight="bold")
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=180)
    plt.close(fig)
    log(f"{save_path.name} ✓", "OK")


def write_series_csv(old: List[Dict], new: List[Dict], save_path: Path) -> None:
    keys = sorted({k for r in old + new for k in r if isinstance(r[k], (int, float))})
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with save_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case", "frame"] + keys)
        for tag, rows in (("old", old), ("exact", new)):
            for i, r in enumerate(rows):
                w.writerow([tag, i] + [r.get(k, "") for k in keys])
    log(f"{save_path.name} ✓", "OK")


def analyze_local_all(outdir: Path, save_path: Path) -> int:
    """run_wsl 分析回调：只画新算例 x-t 图。"""
    ver = require_yt()
    log(f"yt={ver}, output_pro extraction_mode='yt'")
    rows = load_series(outdir, workers=4)
    if rows:
        plot_density_timespace(rows, save_path)
    return len(rows)


def compare_stats(old: List[Dict], new: List[Dict],
                  keys: Tuple[str, ...] = ("targ_xc", "targ_x1", "shld_x1",
                                           "samp_x1", "dens_max")) -> Dict:
    """在公共时间窗内把新序列插值到旧帧时刻，给出差异摘要。"""
    if not old or not new:
        return {}
    t_old = _col(old, "t")
    t_new = _col(new, "t")
    lo, hi = max(t_old[0], t_new[0]), min(t_old[-1], t_new[-1])
    if hi <= lo:
        return {}
    out: Dict[str, Dict[str, float]] = {}
    for key in keys:
        a_all = _col(old, key)
        b_all = _col(new, key)
        good_old = np.isfinite(a_all) & np.isfinite(t_old) & (t_old >= lo) & (t_old <= hi)
        good_new = np.isfinite(b_all) & np.isfinite(t_new)
        if good_old.sum() < 3 or good_new.sum() < 3:
            continue
        a, t_a = a_all[good_old], t_old[good_old]
        b, t_b = b_all[good_new], t_new[good_new]
        b_i = np.interp(t_a, t_b, b)
        d = np.abs(a - b_i)
        rel = d / np.maximum(np.abs(a), 1e-30)
        out[key] = {
            "max_abs": float(np.nanmax(d)),
            "median_rel": float(np.nanmedian(rel)),
        }
    return out


def make_comparison(depth: int = 2, new_root: Optional[Path] = None,
                    outdir: Optional[Path] = None, workers: int = 4) -> Dict:
    """生成 2 µm 输入核对之外的物理曲线对照。"""
    ver = require_yt()
    log(f"yt={ver}, output_pro extraction_mode='yt'")
    new_root = new_root or eb.output_dir(depth)
    outdir = outdir or eb.plots_dir(depth)
    old_root = old_src(depth)
    old = load_series(old_root, workers=workers)
    new = load_series(new_root, workers=workers)
    outdir.mkdir(parents=True, exist_ok=True)
    plot_density_timespace(new, outdir / "dens_timespace_exact.png")
    plot_profiles(old, new, outdir / "density_profiles_old_vs_exact.png")
    plot_series(old, new, outdir / "scalar_history_old_vs_exact.png")
    write_series_csv(old, new, outdir / "series_old_vs_exact.csv")
    summary = {
        "depth_um": depth,
        "old_frames": len(old),
        "exact_frames": len(new),
        "old_t_ns": [float(_col(old, "t")[0] * 1e9), float(_col(old, "t")[-1] * 1e9)] if old else [],
        "exact_t_ns": [float(_col(new, "t")[0] * 1e9), float(_col(new, "t")[-1] * 1e9)] if new else [],
        "stats": compare_stats(old, new),
        "figures": [str(outdir / n) for n in (
            "dens_timespace_exact.png", "density_profiles_old_vs_exact.png",
            "scalar_history_old_vs_exact.png")],
    }
    (outdir / "comparison_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=2)
    ap.add_argument("--new", default=None)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    result = make_comparison(
        args.depth,
        Path(args.new) if args.new else None,
        Path(args.outdir) if args.outdir else None,
        args.workers,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
