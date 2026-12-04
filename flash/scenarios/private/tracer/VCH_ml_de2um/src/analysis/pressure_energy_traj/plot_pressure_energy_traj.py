# -*- coding: utf-8 -*-
"""压力系列轨迹平均 + 窗口能量积分 E=∫ρ·e dx 的时间演化图。

读取 tracer_series_ext.csv；五个 tar 不同线型，线性 y 轴；
不覆盖既有 figures/ 线图。
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
DEFAULT_CSV = ANALYSIS / "data" / "tracer_series_ext.csv"
FIG_DIR = HERE / "figures"

TARGETS = ("tar1", "tar2", "tar3", "tar4", "tar6")
STYLES = {"tar1": "-.", "tar2": ":", "tar3": (0, (3, 1, 1, 1)),
          "tar4": (0, (5, 1)), "tar6": (0, (1, 1))}
COLORS = {"tar1": "tab:purple", "tar2": "tab:orange", "tar3": "tab:brown",
          "tar4": "tab:olive", "tar6": "tab:pink"}

PRESSURES = ("pres_Mbar", "pele_Mbar", "pion_Mbar", "prad_Mbar")
ENERGIES = ("E_eele", "E_eion", "E_rad", "E_eint", "E_ener")
LABELS = {
    "pres_Mbar": r"Total pressure $p$ [Mbar]",
    "pele_Mbar": r"Electron pressure $p_e$ [Mbar]",
    "pion_Mbar": r"Ion pressure $p_i$ [Mbar]",
    "prad_Mbar": r"Radiation pressure $p_r$ [Mbar]",
    "E_eele": r"$E_e=\int\rho e_e dx$ [erg/cm$^2$]",
    "E_eion": r"$E_i=\int\rho e_i dx$ [erg/cm$^2$]",
    "E_rad": r"$E_r=\int\rho e_r dx$ [erg/cm$^2$]",
    "E_eint": r"$E_{int}=\int\rho e_{int} dx$ [erg/cm$^2$]",
    "E_ener": r"$E_{tot}=\int\rho e dx$ [erg/cm$^2$]",
}


def load_series(csv_path: Path, quantities: tuple[str, ...]) -> dict:
    out = {q: {t: ([], []) for t in TARGETS} for q in quantities}
    with csv_path.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            tar = r["tar"]
            if tar not in TARGETS:
                continue
            t = float(r["t_ns"])
            for q in quantities:
                v = float(r[q])
                if np.isfinite(v):
                    out[q][tar][0].append(t)
                    out[q][tar][1].append(v)
    return out


def plot_all(csv_path: Path) -> list[Path]:
    plt.rcParams.update({
        "font.size": 18, "axes.titlesize": 21, "axes.labelsize": 19,
        "xtick.labelsize": 17, "ytick.labelsize": 17,
        "legend.fontsize": 14, "axes.linewidth": 1.8,
        "figure.dpi": 120, "savefig.dpi": 200,
        "font.family": "DejaVu Sans",
    })
    data = load_series(csv_path, PRESSURES + ENERGIES)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    for key in PRESSURES + ENERGIES:
        fig, ax = plt.subplots(figsize=(10, 6.5))
        for tar in TARGETS:
            ts, ys = data[key][tar]
            if not ts:
                continue
            o = np.argsort(ts)
            ax.plot(np.asarray(ts)[o], np.asarray(ys)[o],
                    color=COLORS[tar], ls=STYLES[tar], lw=2.0, label=tar)
        ax.set_yscale("linear")
        ax.set_xlabel("Time [ns]")
        ax.set_ylabel(LABELS[key])
        ax.set_title(f"VCH_ml_de2um: {key} along tracer trajectories")
        ax.grid(alpha=0.3, lw=0.8)
        ax.legend(loc="best", ncol=2, framealpha=0.9)
        fig.tight_layout()
        path = FIG_DIR / f"fig_{key}_vs_t_linear.png"
        fig.savefig(path)
        plt.close(fig)
        made.append(path)
        print(f"  {path.name}")
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    args = ap.parse_args()
    if not args.csv.exists():
        print(f"CSV 不存在: {args.csv}")
        return 2
    paths = plot_all(args.csv)
    print(f"{len(paths)} 张压力/能量轨迹图 → {FIG_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
