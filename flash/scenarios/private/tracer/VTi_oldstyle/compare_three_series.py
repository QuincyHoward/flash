"""base / L1500 / L500 三系列同设置对比（output_pro + yt）。

三个系列设置相同（V 屏蔽 + CH + Ti 示踪 + He，8.00e-02 档），差别只在计算域、
分辨率和 tmax。数据读取统一走 output_pro + yt 叶子块路径。

用法:
  python compare_three_series.py --depth 2
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import exact_analysis as ea
import exact_builder as eb

SERIES = {"base": "#1f4e79", "L1500": "#548235", "L500": "#c00000"}


def old_src_tag(tag: str) -> Path | None:
    root = eb.old_input_root()
    case = root / tag / f"{tag}2026"
    dirs = sorted(case.glob("hdf5files_*/src_*"))
    return dirs[-1] if dirs else None


def run_dirs(depth: int) -> Dict[str, Path | None]:
    base = ea.old_src(depth)
    l1500 = old_src_tag(f"ReDo042sp_CH042sp{depth}umL8.00e-02")
    l500 = eb.HERE / "flash_output" / f"VTi{depth}L500"
    return {"base": base, "L1500": l1500, "L500": l500 if l500.is_dir() else None}


def write_csv(data: Dict[str, List[Dict]], out: Path, depth: int) -> None:
    keys = sorted({k for rows in data.values() for r in rows for k in r
                   if isinstance(r[k], (int, float))})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["series", "depth_um", "frame"] + keys)
        for tag, rows in data.items():
            for i, r in enumerate(rows):
                w.writerow([tag, depth, i] + [r.get(k, "") for k in keys])


def plot(data: Dict[str, List[Dict]], out: Path) -> None:
    ea._setup_style()
    keys = [("targ_xc", "Ti centroid [um]"), ("dens_max", "rho_max [g/cm3]")]
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for ax, (key, ylab) in zip(axes, keys):
        for tag, rows in data.items():
            t = ea._col(rows, "t") * 1e9
            y = ea._col(rows, key)
            m = np.isfinite(t) & np.isfinite(y)
            if m.any():
                ax.plot(t[m], y[m], lw=2.2, color=SERIES[tag], label=tag)
        ax.set(xlabel="t [ns]", ylabel=ylab, title=key)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=12)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=180)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=2)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    ea.require_yt()
    dirs = run_dirs(args.depth)
    data: Dict[str, List[Dict]] = {}
    for tag, root in dirs.items():
        if root is None or not root.is_dir():
            print(f"  [!] {tag}: 找不到输出目录")
            data[tag] = []
            continue
        data[tag] = ea.load_series(root, args.workers)

    out = eb.PLOTS_ROOT / "three_series"
    write_csv(data, out / "three_series_scalars.csv", args.depth)
    plot(data, out / "three_series_summary.png")
    print(f"[OK] {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
