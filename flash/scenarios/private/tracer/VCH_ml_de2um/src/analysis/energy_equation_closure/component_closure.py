# -*- coding: utf-8 -*-
"""电子/离子/辐射分量闭合诊断。"""
from __future__ import annotations

import argparse
import csv

import numpy as np

from amr_cell_state import load_state_cache
from closure_config import DATA_DIR


def _div_face(field: np.ndarray, dx: float) -> np.ndarray:
    face = 0.5 * (field[:-1] + field[1:])
    div = np.empty_like(field)
    div[1:-1] = (face[1:] - face[:-1]) / dx
    div[0] = div[-1] = 0.0
    return div


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--step", type=int, default=10)
    args = ap.parse_args()
    state = load_state_cache()
    x = state["x_grid_cm"]
    dx = float(x[1] - x[0])
    rows = []
    for i in range(0, len(state["t_ns"]) - 1, args.step):
        j = i + 1
        dt = max((state["t_ns"][j] - state["t_ns"][i]) * 1e-9, 1e-30)
        s = {k: v[i] for k, v in state.items()
             if k not in ("t_ns", "x_grid_cm")}
        e = {k: v[j] for k, v in state.items()
             if k not in ("t_ns", "x_grid_cm")}
        dens = 0.5 * (s["dens"] + e["dens"])
        vel = 0.5 * (s["velx"] + e["velx"])
        for comp, ename, pname in (("ele", "eele", "pele"),
                                   ("ion", "eion", "pion"),
                                   ("rad", "erad", "prad")):
            U0 = s["dens"] * s[ename]
            U1 = e["dens"] * e[ename]
            dudt = (U1 - U0) / dt
            adv = _div_face(dens * vel * 0.5 * (s[ename] + e[ename]), dx)
            divv = _div_face(vel, dx)
            pwork = 0.5 * (s[pname] + e[pname]) * divv
            res = dudt + adv + pwork
            if comp == "ele":
                cond = 0.5 * (s["cond"] + e["cond"])
                tele = 0.5 * (s["tele"] + e["tele"])
                cface = 0.5 * (cond[:-1] + cond[1:])
                qf = -cface * (tele[1:] - tele[:-1]) / dx
                cond_div = np.empty_like(tele)
                cond_div[1:-1] = (qf[1:] - qf[:-1]) / dx
                cond_div[0] = qf[0] / dx
                cond_div[-1] = -qf[-1] / dx
                res += cond_div
                laser = dens * 0.5 * (s["depo"] + e["depo"]) / dt
                res -= laser
                rad_src = 0.5 * ((s["emis"] - s["absr"])
                                 + (e["emis"] - e["absr"]))
                res += rad_src  # electron loses to radiation (sign diagnostic)
            if comp == "rad":
                D = 0.5 * (s["mgdc"] + e["mgdc"])
                ur = 1.5 * (s["prad"] + e["prad"])
                Df = 0.5 * (D[:-1] + D[1:])
                qf = -Df * (ur[1:] - ur[:-1]) / dx
                rad_div = np.empty_like(ur)
                rad_div[1:-1] = (qf[1:] - qf[:-1]) / dx
                rad_div[0] = qf[0] / dx
                rad_div[-1] = -qf[-1] / dx
                res += rad_div
                rad_src = 0.5 * ((s["emis"] - s["absr"])
                                 + (e["emis"] - e["absr"]))
                res -= rad_src
            step = max(1, len(x) // 96)
            for k in range(0, len(x), step):
                rows.append({
                    "t_ns": state["t_ns"][i], "x_um": x[k] * 1e4,
                    "component": comp, "dudt": dudt[k],
                    "adv": adv[k], "pwork": pwork[k], "residual": res[k],
                })
    out = DATA_DIR / "component_closure.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                        for k, v in r.items()})
    print(f"component rows {len(rows)} → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
