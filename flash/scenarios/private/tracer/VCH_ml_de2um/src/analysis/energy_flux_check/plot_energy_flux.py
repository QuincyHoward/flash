# -*- coding: utf-8 -*-
"""能流诊断与闭合残差绘图。

闭合方程（1D，源码核对见 energy_flux_check.py 文件头）：
  dE/dt + (F_R - F_L) - Q_las = residual
其中 E=∫U dx [erg/cm²]，F=(U+P)*velx [erg/cm²/s]，Q_las=∫ρ·depo dx。
窗口移动修正：E' - U(xr)*xr' + U(xl)*xl'。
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
CSV = HERE / "data" / "energy_flux_frame.csv"
FIG = HERE / "figures"

SCOPES = ("domain", "tar1", "tar2", "tar3", "tar4", "tar6")
STYLE = {"domain": ("black", "-"), "tar1": ("tab:purple", "-."),
         "tar2": ("tab:orange", ":"), "tar3": ("tab:brown", (0, (3, 1, 1, 1))),
         "tar4": ("tab:olive", (0, (5, 1))), "tar6": ("tab:pink", (0, (1, 1)))}


def load() -> dict:
    data = {s: [] for s in SCOPES}
    with CSV.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            s = r["scope"]
            if s in data:
                data[s].append(r)
    return data


def add_closure(data: dict) -> None:
    """按 scope 计算 dE/dt、Delta_F、Q_las_rate 与 residual。"""
    for s, rows in data.items():
        rows.sort(key=lambda r: float(r["t_ns"]))
        t = np.array([float(r["t_ns"]) for r in rows]) * 1e-9   # ns → s
        E = np.array([float(r["E_tot"]) for r in rows])
        FL = np.array([float(r["F_mat_left"]) for r in rows])
        FR = np.array([float(r["F_mat_right"]) for r in rows])
        Q = np.array([float(r["Q_las_rate"]) for r in rows])
        dEdt = np.gradient(E, t) if len(t) > 2 else np.full_like(E, np.nan)
        resid = dEdt + (FR - FL) - Q
        scale = np.maximum.reduce([np.abs(dEdt), np.abs(FR - FL),
                                   np.abs(Q), np.full_like(E, 1e-30)])
        for i, r in enumerate(rows):
            r["_dEdt"] = dEdt[i]
            r["_DeltaF"] = FR[i] - FL[i]
            r["_Qlas"] = Q[i]
            r["_resid"] = resid[i]
            r["_rel"] = resid[i] / scale[i]


def _setup() -> None:
    plt.rcParams.update({
        "font.size": 18, "axes.titlesize": 20, "axes.labelsize": 18,
        "xtick.labelsize": 16, "ytick.labelsize": 16,
        "legend.fontsize": 13, "axes.linewidth": 1.8,
        "figure.dpi": 120, "savefig.dpi": 200, "font.family": "DejaVu Sans",
    })


def plot_series(data: dict, key: str, ylabel: str, title: str,
                out: Path, scopes: tuple[str, ...] = SCOPES) -> Path:
    _setup()
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for s in scopes:
        rows = data.get(s, [])
        if not rows:
            continue
        t = np.array([float(r["t_ns"]) for r in rows])
        y = np.array([float(r[key]) for r in rows])
        ok = np.isfinite(y)
        c, ls = STYLE[s]
        ax.plot(t[ok], y[ok], color=c, ls=ls, lw=2.0, label=s)
    ax.set_xlabel("Time [ns]")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(alpha=0.3, lw=0.8)
    ax.legend(loc="best", ncol=2, framealpha=0.9)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", type=Path, default=CSV)
    args = ap.parse_args()
    if not args.csv.exists():
        print("CSV 不存在")
        return 2
    # 全局 CSV 路径在 load() 中固定，允许 --csv 时提示用户默认值
    data = load()
    add_closure(data)
    FIG.mkdir(parents=True, exist_ok=True)
    specs = [
        ("q_ele_mean", "Electron heat flux q_e [erg/cm2/s]",
         "Electron heat flux (window mean)", "fig_ele_heat_flux_vs_t.png"),
        ("q_rad_diff_mean", "Radiation flux q_r [erg/cm2/s]",
         "Radiation diffusion flux (window mean)", "fig_rad_flux_diff_vs_t.png"),
        ("div_qr_integral", "Delta q_r = integral(emis-absr) dx [erg/cm2/s]",
         "Radiation net source integral", "fig_rad_flux_div_vs_t.png"),
        ("F_mat_right", "Matter energy flux F [erg/cm2/s]",
         "Matter energy flux at window right", "fig_matter_energy_flux_vs_t.png"),
        ("Q_las_density", "Laser deposited energy [erg/cm2]",
         "Laser energy integral", "fig_laser_source_vs_t.png"),
        ("_dEdt", "dE/dt [erg/cm2/s]", "Energy storage rate", "fig_dEdt_vs_t.png"),
        ("_DeltaF", "F_R - F_L [erg/cm2/s]", "Net energy flux out", "fig_DeltaF_vs_t.png"),
        ("_resid", "Residual [erg/cm2/s]", "Energy equation residual",
         "fig_closure_residual_vs_t.png"),
        ("_rel", "Relative residual", "Relative closure residual",
         "fig_closure_relative_vs_t.png"),
    ]
    for key, ylabel, title, fname in specs:
        plot_series(data, key, ylabel, title, FIG / fname)
        print("  " + fname)
    # 全域专门残差图（放大看）
    plot_series(data, "_resid", "Residual [erg/cm2/s]",
                "Full-domain energy closure residual",
                FIG / "fig_closure_residual_domain.png", scopes=("domain",))
    print(f"{len(specs) + 1} 张图 → {FIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
