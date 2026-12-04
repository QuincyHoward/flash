# -*- coding: utf-8 -*-
"""Plot direct-export energy closure evidence."""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from closure_config import DATA, FIGS


def read_csv(name: str) -> list[dict]:
    with (DATA / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    FIGS.mkdir(parents=True, exist_ok=True)
    rows = read_csv("cell_closure.csv")
    if rows and "status" in rows[0]:
        t = np.array([float(r["t_ns"]) for r in rows])
        fig, ax = plt.subplots(figsize=(11, 6))
        keys = [("total_median", "total"), ("src_median", "source split"),
                ("comp_median", "component")]
        for key, label in keys:
            ax.plot(t, [float(r.get(key, np.nan)) for r in rows],
                    marker="o", label=f"{label} median")
        ax.set_yscale("log")
        ax.set_xlabel("Time [ns]")
        ax.set_ylabel("Relative residual")
        ax.set_title("Direct-export energy closure residuals")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIGS / "fig_closure_residuals.png", dpi=180)
        plt.close(fig)

        fig, ax = plt.subplots(figsize=(11, 6))
        ax.plot(t, [float(r.get("comp_linf", np.nan)) for r in rows],
                marker="o", color="tab:red")
        ax.axhline(1e-3, color="k", ls="--", label="PASS threshold")
        ax.set_yscale("log")
        ax.set_xlabel("Time [ns]")
        ax.set_ylabel("Component Linf relative residual")
        ax.set_title("Component worst-cell residual")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIGS / "fig_component_linf.png", dpi=180)
        plt.close(fig)

    grows = read_csv("group_closure.csv")
    if grows:
        t = np.array([float(r["t_ns"]) for r in grows])
        fig, ax = plt.subplots(figsize=(11, 6))
        ax.plot(t, [float(r["r_energy_rel_median"]) for r in grows],
                marker="o", color="tab:purple", label="sum(rNN) vs erad")
        ax.set_yscale("log")
        ax.set_xlabel("Time [ns]")
        ax.set_ylabel("Relative difference")
        ax.set_title("Multigroup radiation energy consistency")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        fig.savefig(FIGS / "fig_group_energy.png", dpi=180)
        plt.close(fig)
    print("closure evidence figures →", FIGS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
