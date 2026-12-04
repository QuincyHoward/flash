# -*- coding: utf-8 -*-
"""能流 x-t 诊断图：从 chk 逐帧计算 q_ele / q_rad_diff / F_mat 场。"""
from __future__ import annotations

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

RUN = tracer_io.SCEN / "flash_output" / "outputfiles" / "run_hpc_1p6ns"
FIG = HERE / "figures"
CACHE = HERE / "data" / "flux_fields.npz"
X_RANGE = (-400.0, 100.0)
NX = 4096

_XG = None


def _init(xg):
    global _XG
    _XG = xg


def _interp(x, v, g):
    ok = np.isfinite(x) & np.isfinite(v)
    if ok.sum() < 2:
        return np.full(g.shape, np.nan)
    o = np.argsort(x[ok])
    return np.interp(g, x[ok][o], v[ok][o], left=np.nan, right=np.nan)


def frame(pstr: str) -> dict:
    import energy_flux_check as efc
    fr = tracer_io.read_frame(Path(pstr), efc.FLUX_VARS)
    x = fr["x"]
    dens, vel = fr["dens"], fr["velx"]
    u_tot = dens * (fr["eele"] + fr["eion"] + fr["erad"]) + 0.5 * dens * vel**2
    F_mat = (u_tot + fr["pres"]) * vel
    qe = -fr["cond"] * efc._finite_gradient(x, fr["tele"])
    ur = 3.0 * fr["prad"]
    qr = -fr["mgdc"] * efc._finite_gradient(x, ur)
    return {"t": fr["time"] * 1e9,
            "F_mat": _interp(x, F_mat, _XG),
            "q_ele": _interp(x, qe, _XG),
            "q_rad": _interp(x, qr, _XG)}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args()
    files = sorted(RUN.glob("*hdf5_chk_*"))
    g = np.linspace(X_RANGE[0], X_RANGE[1], NX)
    if args.rebuild or not CACHE.exists():
        print(f"[xt] rebuild {len(files)} frames, nx={NX}")
        with mp.Pool(4, initializer=_init, initargs=(g,)) as pool:
            rows = pool.map(frame, [str(p) for p in files], chunksize=2)
        rows.sort(key=lambda r: r["t"])
        t = np.array([r["t"] for r in rows])
        out = {k: np.vstack([r[k] for r in rows])
               for k in ("F_mat", "q_ele", "q_rad")}
        np.savez_compressed(CACHE, t_ns=t, x_grid=g, **out)
    else:
        with np.load(CACHE) as z:
            t, g = z["t_ns"], z["x_grid"]
            out = {k: z[k] for k in ("F_mat", "q_ele", "q_rad")}
    plt.rcParams.update({"font.size": 17, "axes.titlesize": 20,
                         "axes.labelsize": 18, "figure.dpi": 120,
                         "savefig.dpi": 200, "font.family": "DejaVu Sans"})
    te = np.concatenate([[t[0] - 0.005], (t[:-1] + t[1:]) / 2,
                         [t[-1] + 0.005]])
    xm = (g[:-1] + g[1:]) / 2
    xe = np.concatenate([[g[0] - (xm[0] - g[0])], xm,
                         [g[-1] + (g[-1] - xm[-1])]])
    FIG.mkdir(parents=True, exist_ok=True)
    for k, label in (("F_mat", "Matter energy flux [erg/cm2/s]"),
                     ("q_ele", "Electron heat flux [erg/cm2/s]"),
                     ("q_rad", "Radiation flux [erg/cm2/s]")):
        fig, ax = plt.subplots(figsize=(11, 7))
        m = ax.pcolormesh(xe, te, np.ma.masked_invalid(out[k]),
                          cmap="viridis", shading="flat")
        ax.set_xlabel("x [um]")
        ax.set_ylabel("Time [ns]")
        ax.set_title(f"VCH_ml_de2um: {k}")
        fig.colorbar(m, ax=ax, label=label)
        fig.tight_layout()
        p = FIG / f"fig_{k}_xt.png"
        fig.savefig(p)
        plt.close(fig)
        print("  " + p.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
