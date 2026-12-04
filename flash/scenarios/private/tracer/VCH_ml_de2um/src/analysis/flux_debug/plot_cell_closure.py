# -*- coding: utf-8 -*-
"""逐块能量守恒诊断图（instrumented chk）。"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
CSV = HERE / "data" / "block_closure.csv"
FIG = HERE / "figures"


def load():
    with CSV.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    rows = load()
    FIG.mkdir(parents=True, exist_ok=True)
    t = np.array([float(r["t_ns"]) for r in rows])
    resid = np.array([float(r["resid_src"]) for r in rows])
    scale = np.maximum(np.array([max(abs(float(r["U"])), abs(float(r["U0"])))
                                 for r in rows]), 1e-30)
    rel = resid / scale
    plt.rcParams.update({"font.size": 16, "axes.titlesize": 19,
                         "axes.labelsize": 17, "figure.dpi": 120,
                         "savefig.dpi": 200, "font.family": "DejaVu Sans"})

    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.scatter(t, resid, s=4, alpha=0.25)
    ax.set_xlabel("Time [ns]")
    ax.set_ylabel("Source residual [erg/cm2]")
    ax.set_title("Per-block energy source residual (instrumented chk)")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "fig_block_source_residual.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.scatter(t, rel, s=4, alpha=0.25)
    ax.set_xlabel("Time [ns]")
    ax.set_ylabel("Relative residual")
    ax.set_title("Per-block relative source residual")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "fig_block_relative_residual.png")
    plt.close(fig)

    # x-t 残差热图（按 block 中心）
    xc = np.array([(float(r["x_min_um"]) + float(r["x_max_um"])) / 2 for r in rows])
    bins = np.linspace(xc.min(), xc.max(), 120)
    tb = np.linspace(t.min(), t.max(), 80)
    H, _, _ = np.histogram2d(xc, t, bins=[bins, tb],
                             weights=np.abs(resid))
    C, _, _ = np.histogram2d(xc, t, bins=[bins, tb])
    H = np.divide(H, C, out=np.full_like(H, np.nan), where=C > 0)
    fig, ax = plt.subplots(figsize=(11, 7))
    m = ax.pcolormesh(bins, tb, H.T, cmap="inferno",
                      shading="flat")
    ax.set_xlabel("x [um]")
    ax.set_ylabel("Time [ns]")
    ax.set_title("|Per-block source residual| x-t map")
    fig.colorbar(m, ax=ax, label="residual [erg/cm2]")
    fig.tight_layout()
    fig.savefig(FIG / "fig_block_residual_xt.png")
    plt.close(fig)
    print(f"3 图 → {FIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
