# -*- coding: utf-8 -*-
"""构造逐位置能量密度、能流散度与源项候选。"""
from __future__ import annotations

import numpy as np

A_RAD = 7.5657e-15  # erg cm^-3 K^-4


def _pick(a: np.ndarray, b: np.ndarray, time: str) -> np.ndarray:
    if time == "left":
        return a
    if time == "right":
        return b
    return 0.5 * (a + b)


def _energy_density(s: dict, u_name: str) -> np.ndarray:
    dens, vx = s["dens"], s.get("velx", np.zeros_like(s["dens"]))
    kin = 0.5 * dens * vx * vx
    if u_name == "u_ener":
        return dens * s["ener"]
    if u_name == "u_eint":
        return kin + dens * s["eint"]
    if u_name == "u_3t":
        return kin + dens * (s["eele"] + s["eion"] + s["erad"])
    gamma = s["game"] - 1.0
    gamma = np.where(np.isfinite(gamma) & (np.abs(gamma) > 1e-12), gamma,
                     np.nan)
    return kin + s["pres"] / gamma


def _face_divergence(flux: np.ndarray, dx: float) -> np.ndarray:
    """由 cell-centered F(x) 近似面通量 F_{i+1/2}=(F_i+F_{i+1})/2。"""
    face = 0.5 * (flux[:-1] + flux[1:])
    div = np.empty_like(flux)
    div[1:-1] = (face[1:] - face[:-1]) / dx
    div[0] = (face[0] - face[0]) / dx
    div[-1] = (face[-1] - face[-1]) / dx
    return div


def build_candidates(s0: dict, s1: dict, method: dict,
                     x_cm: np.ndarray) -> dict:
    """s0/s1 为相邻两帧固定网格状态；method 指定候选组合。"""
    dt = max((s1["t_ns"] - s0["t_ns"]) * 1e-9, 1e-30)
    dx = float(x_cm[1] - x_cm[0])

    u0 = _energy_density(s0, method["u"])
    u1 = _energy_density(s1, method["u"])
    dudt = (u1 - u0) / dt

    tmode = method["time"]
    dens = _pick(s0["dens"], s1["dens"], tmode)
    vx = _pick(s0["velx"], s1["velx"], tmode)
    U = _pick(u0, u1, tmode)
    if method["p"] == "parts":
        pres = _pick(s0["pele"] + s0["pion"] + s0["prad"],
                     s1["pele"] + s1["pion"] + s1["prad"], tmode)
    else:
        pres = _pick(s0["pres"], s1["pres"], tmode)
    f_mat = (U + pres) * vx  # U 已是体能量密度

    div_f = _face_divergence(f_mat, dx)

    if method["qe"] == "cond" and "cond" in s0 and "tele" in s0:
        cond = _pick(s0["cond"], s1["cond"], tmode)
        tele = _pick(s0["tele"], s1["tele"], tmode)
        cface = 0.5 * (cond[:-1] + cond[1:])
        qface = -cface * (tele[1:] - tele[:-1]) / dx
        qe = np.empty_like(tele)
        qe[1:-1] = qface[1:] - qface[:-1]
        qe[0] = qface[0]
        qe[-1] = -qface[-1]
        qe /= dx
        div_f += qe

    if method["qr"] != "off" and "mgdc" in s0:
        D = _pick(s0["mgdc"], s1["mgdc"], tmode)
        if method["qr"] == "prad":
            ur0, ur1 = 3.0 * s0["prad"], 3.0 * s1["prad"]
        else:
            ur0, ur1 = A_RAD * s0["trad"] ** 4, A_RAD * s1["trad"] ** 4
        ur = _pick(ur0, ur1, tmode)
        Dface = 0.5 * (D[:-1] + D[1:])
        qface = -Dface * (ur[1:] - ur[:-1]) / dx
        qr = np.empty_like(ur)
        qr[1:-1] = qface[1:] - qface[:-1]
        qr[0] = qface[0]
        qr[-1] = -qface[-1]
        qr /= dx
        div_f += qr

    dep0, dep1 = s0.get("depo"), s1.get("depo")
    if method["laser"] == "depo_now" and dep0 is not None:
        source = dens * _pick(dep0, dep1, tmode) / dt
    elif method["laser"] == "delta_rho_depo" and dep0 is not None:
        source = (s1["dens"] * dep1 - s0["dens"] * dep0) / dt
    elif method["laser"] == "delta_depo" and dep0 is not None:
        source = dens * (dep1 - dep0) / dt
    else:
        source = np.zeros_like(u0)

    if method["rad"] != "off" and "emis" in s0:
        e0 = s0["emis"] - s0["absr"]
        e1 = s1["emis"] - s1["absr"]
        rad = _pick(e0, e1, tmode)
        if method["rad"] == "emis_absr_times_erad":
            rad = rad * _pick(s0["erad"], s1["erad"], tmode)
        source = source + rad

    residual = dudt + div_f - source
    scale = np.maximum.reduce([
        np.abs(dudt), np.abs(div_f), np.abs(source),
        np.full_like(dudt, 1e-30),
    ])
    return {
        "dudt": dudt, "divF": div_f, "S": source, "residual": residual,
        "rel": residual / scale, "U0": u0, "U1": u1,
    }
