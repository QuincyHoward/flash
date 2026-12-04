# -*- coding: utf-8 -*-
"""plot_tracer_tracks — 示踪层区域平均物理量随时间的演化图。

一个物理量一张图，五个 tar 使用不同线型（沿用 VCH_ml 既有映射）。
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import tracer_io
from tracer_track import QUANTITIES

STYLES = {
    "tar1": "-.",
    "tar2": ":",
    "tar3": (0, (3, 1, 1, 1)),
    "tar4": (0, (5, 1)),
    "tar6": (0, (1, 1)),
}
COLORS = {
    "tar1": "tab:purple",
    "tar2": "tab:orange",
    "tar3": "tab:brown",
    "tar4": "tab:olive",
    "tar6": "tab:pink",
}


def setup_style() -> None:
    plt.rcParams.update({
        "font.size": 18,
        "axes.titlesize": 21,
        "axes.labelsize": 19,
        "xtick.labelsize": 17,
        "ytick.labelsize": 17,
        "legend.fontsize": 15,
        "axes.linewidth": 1.8,
        "figure.dpi": 120,
        "savefig.dpi": 200,
        "font.family": "DejaVu Sans",
    })


def load_series(csv_path: Path) -> dict:
    """→ {quantity: {tar: (t_ns[], value[])}}"""
    out: dict = {q[0]: {t: ([], []) for t in tracer_io.TARGETS}
                 for q in QUANTITIES}
    with csv_path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            tar = r["tar"]
            if tar not in tracer_io.TARGETS:
                continue
            t = float(r["t_ns"])
            for key, _label, _log in QUANTITIES:
                val = float(r[key])
                if np.isfinite(val):
                    out[key][tar][0].append(t)
                    out[key][tar][1].append(val)
    return out


def plot_all(csv_path: Path, out_dir: Path | None = None) -> list[Path]:
    setup_style()
    out_dir = out_dir or tracer_io.FIG_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    data = load_series(csv_path)
    produced: list[Path] = []
    for key, label, logy in QUANTITIES:
        fig, ax = plt.subplots(figsize=(10, 6.5))
        for tar in tracer_io.TARGETS:
            ts, ys = data[key][tar]
            if not ts:
                continue
            order = np.argsort(ts)
            ax.plot(np.asarray(ts)[order], np.asarray(ys)[order],
                    color=COLORS[tar], ls=STYLES[tar], lw=2.0, label=tar)
        if logy:
            ax.set_yscale("log")
        ax.set_xlabel("Time [ns]")
        ax.set_ylabel(label)
        ax.set_title(f"{key} in CH tracer layers (VCH_ml_rTi2um)")
        ax.grid(alpha=0.3, lw=0.8)
        ax.legend(loc="best", ncol=2, framealpha=0.9)
        fig.tight_layout()
        path = out_dir / f"fig_{key}_vs_t.png"
        fig.savefig(path)
        plt.close(fig)
        produced.append(path)
        print(f"  {path.name}")
    return produced


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path,
                    default=tracer_io.DATA_DIR / "tracer_series.csv")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()
    if not args.csv.exists():
        print(f"CSV 不存在: {args.csv}")
        return 2
    paths = plot_all(args.csv, args.out_dir)
    print(f"共 {len(paths)} 张图 → {args.out_dir or tracer_io.FIG_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
