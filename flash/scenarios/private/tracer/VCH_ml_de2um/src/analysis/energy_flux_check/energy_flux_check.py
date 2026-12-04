# -*- coding: utf-8 -*-
"""1D 能量通量与闭合检验（基于 WSL FLASH4.8 源码核对）。

核对结果：
* hy_uhd_prim2flx.F90:54  E = 0.5*rho*u^2 + P/(gamma-1)
* hy_uhd_prim2flx.F90:72  F05ENER_FLUX = (E+P)*velx
* hy_uhd_unsplitUpdateMultiTemp.F90:387-395  分量平流通量 HY_EELE/EION/ERAD_FLUX
  分别由 xflux 给出；压力做功按分压 p_ele/pion/prad。
* RadTrans/F90: emis/absr 源项、mgdc 限流扩散系数；
  q_r_diff = -mgdc*grad(3*prad)（per-volume 近似）。
* Diffuse/ThermalConduction: q_ele = -cond*grad(tele)。

闭合残差（固定全域）：
  residual = dE/dt + (F_R - F_L) - Q_las
移动窗口另加边界移动修正。所有 chk 只读。
"""
from __future__ import annotations

import argparse
import csv
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
sys.path.insert(0, str(ANALYSIS))

import tracer_io  # noqa: E402

DEFAULT_RUN = (tracer_io.SCEN / "flash_output" / "outputfiles" / "run_hpc_1p6ns")
SERIES_CSV = ANALYSIS / "data" / "tracer_series_ext.csv"
OUT_CSV = HERE / "data" / "energy_flux_frame.csv"
AVAIL_TXT = HERE / "data" / "variable_availability.txt"

FLUX_VARS = ["dens", "velx", "pres", "pele", "pion", "prad", "gamc", "game",
             "eele", "eion", "erad", "eint", "ener", "tele", "tion", "trad",
             "ye", "sumy", "emis", "absr", "mgdc", "cond", "fllm", "depo"
             ] + list(tracer_io.TARGETS)

_TARGET_WINDOWS = None


def _init_worker(windows: dict) -> None:
    global _TARGET_WINDOWS
    _TARGET_WINDOWS = windows


def load_windows() -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """从 ext CSV 读每 tar 的 (t_ns, xl_um, xr_um) 动态半高边界。"""
    data = {t: ([], [], []) for t in tracer_io.TARGETS}
    with SERIES_CSV.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            tar = r["tar"]
            if tar not in data:
                continue
            ts, xs, xe = data[tar]
            t, xl, xr = float(r["t_ns"]), float(r["xl_um"]), float(r["xr_um"])
            if np.isfinite(t) and np.isfinite(xl) and np.isfinite(xr):
                ts.append(t); xs.append(xl); xe.append(xr)
    return {k: (np.asarray(v[0]), np.asarray(v[1]), np.asarray(v[2]))
            for k, v in data.items()}


def _finite_gradient(x_um: np.ndarray, y: np.ndarray) -> np.ndarray:
    """梯度 d/dx，x/y 单位无所谓，返回 y 每 µm；非有限位置填 nan。"""
    good = np.isfinite(x_um) & np.isfinite(y)
    if good.sum() < 2:
        return np.full_like(y, np.nan)
    g = np.full_like(y, np.nan, dtype=float)
    xg, yg = x_um[good], y[good]
    g[good] = np.gradient(yg, xg)
    return g


def process_frame(pstr: str) -> list[dict]:
    """单帧 -> 全域 + 每 tar 窗口的能流诊断/闭合行。"""
    fr = tracer_io.read_frame(Path(pstr), FLUX_VARS)
    x = fr["x"]                       # µm
    dx_cm = fr["cell_widths"] * 1e-4  # cm
    t = fr["time"] * 1e9
    d = tracer_io.derived(fr)
    dens = fr["dens"]
    vel = fr["velx"]

    missing = set(fr["missing"])
    # 3T 总能密度（per-volume）：dens*e_i + dens*e_e + dens*e_r + kinetic
    u_tot = dens * (fr["eele"] + fr["eion"] + fr["erad"]) + 0.5 * dens * vel**2 if not (
        {"eele", "eion", "erad"} & missing) else np.full_like(dens, np.nan)
    # FLASH prim2flx 口径：E = 0.5*rho*u^2 + P/(gamma-1)
    game = fr.get("game", fr.get("gamc"))
    u_flash = 0.5 * dens * vel**2 + fr["pres"] / (game - 1.0) if (
        "pres" not in missing and game is not None) else np.full_like(dens, np.nan)

    # 物质能流（3T 分压口径，与 hy_uhd_prim2flx 的 (E+P)*v 对应）
    F_mat = (u_tot + fr["pres"]) * vel
    F_ele = (dens * fr["eele"] + fr["pele"]) * vel if "eele" not in missing else np.full_like(dens, np.nan)
    F_ion = (dens * fr["eion"] + fr["pion"]) * vel if "eion" not in missing else np.full_like(dens, np.nan)
    F_rad = (dens * fr["erad"] + fr["prad"]) * vel if "erad" not in missing else np.full_like(dens, np.nan)
    F_kin = 0.5 * dens * vel**3

    # 电子热流 q_ele = -cond * grad(tele[K])
    q_ele = (-fr["cond"] * _finite_gradient(x, fr["tele"])
             if "cond" not in missing else np.full_like(dens, np.nan))
    # 辐射扩散通量（per-volume 近似）
    ur = 3.0 * d["prad_Mbar"] * 1e12        # erg/cm3
    q_rad = (-fr["mgdc"] * _finite_gradient(x, ur)
             if "mgdc" not in missing else np.full_like(dens, np.nan))
    # 源项散度
    div_qr = fr["emis"] - fr["absr"] if not ({"emis", "absr"} & missing) else np.full_like(dens, np.nan)
    # 激光沉积（PER_MASS erg/g -> erg/cm3/s 由 d/dt 处理，这里存体密度 erg/cm3）
    q_las_density = dens * fr["depo"] if "depo" not in missing else np.full_like(dens, np.nan)

    def _scope_rows(name: str, xl: float, xr: float) -> dict:
        if np.isfinite(xl) and np.isfinite(xr):
            m = (x >= xl) & (x <= xr)
        else:
            m = np.ones_like(x, dtype=bool)
        def _integ(v):
            if not np.any(np.isfinite(v[m])):
                return float("nan")
            return float(np.nansum(v[m] * dx_cm[m]))
        def _avg(v):
            return float(np.nanmean(v[m])) if np.any(np.isfinite(v[m])) else float("nan")
        # depo 是每步沉积能量（erg/g），除以 dt 才是功率源 [erg/cm2/s]
        q_las_rate = (_integ(q_las_density) / fr["dt"]
                      if np.isfinite(fr.get("dt", np.nan)) and fr["dt"] > 0
                      else float("nan"))
        return {
            "t_ns": t, "scope": name,
            "xl_um": xl if np.isfinite(xl) else float(x[m].min()),
            "xr_um": xr if np.isfinite(xr) else float(x[m].max()),
            "E_tot": _integ(u_flash), "E_3T": _integ(u_tot), "E_flash": _integ(u_flash),
            "F_mat_left": float(((u_flash + fr["pres"]) * vel)[m][0]) if m.any() else float("nan"),
            "F_mat_right": float(((u_flash + fr["pres"]) * vel)[m][-1]) if m.any() else float("nan"),
            "q_ele_mean": _avg(q_ele), "q_rad_diff_mean": _avg(q_rad),
            "div_qr_integral": _integ(div_qr),
            "Q_las_density": _integ(q_las_density), "Q_las_rate": q_las_rate,
            "u_tot_mean": _avg(u_tot), "u_flash_mean": _avg(u_flash),
            "F_ele_mean": _avg(F_ele), "F_ion_mean": _avg(F_ion),
            "F_rad_mean": _avg(F_rad), "F_kin_mean": _avg(F_kin),
        }

    rows = [_scope_rows("domain", float("nan"), float("nan"))]
    for tar in tracer_io.TARGETS:
        w = _TARGET_WINDOWS.get(tar)
        if w is None:
            continue
        ts, xls, xrs = w
        i = int(np.argmin(np.abs(ts - t)))
        if abs(ts[i] - t) < 0.05:  # 0.05 ns 容差
            rows.append(_scope_rows(tar, float(xls[i]), float(xrs[i])))
    return rows


FIELDS = [
    "t_ns", "scope", "xl_um", "xr_um", "E_tot", "E_3T", "E_flash",
    "F_mat_left", "F_mat_right", "q_ele_mean", "q_rad_diff_mean",
    "div_qr_integral", "Q_las_density", "Q_las_rate", "u_tot_mean",
    "u_flash_mean", "F_ele_mean", "F_ion_mean", "F_rad_mean", "F_kin_mean",
]


def audit_variables(files: list[Path]) -> None:
    import h5py
    f = h5py.File(files[0], "r")
    vn = [str(n).strip("[]b' ").strip() for n in f["unknown names"][()]]
    f.close()
    avail = [v for v in FLUX_VARS if v in vn]
    miss = [v for v in FLUX_VARS if v not in vn]
    AVAIL_TXT.parent.mkdir(parents=True, exist_ok=True)
    AVAIL_TXT.write_text(
        "chk sample: " + str(files[0]) + "\n"
        "AVAILABLE: " + ", ".join(avail) + "\n"
        "MISSING: " + ", ".join(miss) + "\n", encoding="utf-8")
    print(f"[audit] available={len(avail)}/{len(FLUX_VARS)}; missing={miss}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    files = sorted(args.run_dir.glob("*hdf5_chk_*"))
    if not files:
        print("未找到 chk")
        return 2
    audit_variables(files)
    windows = load_windows()
    with mp.Pool(args.workers, initializer=_init_worker,
                 initargs=(windows,)) as pool:
        nested = pool.map(process_frame, [str(p) for p in files], chunksize=2)
    rows = [r for group in nested for r in group]
    rows.sort(key=lambda r: (r["scope"], r["t_ns"]))
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.10g}" if isinstance(r[k], float) else r[k])
                        for k in FIELDS})
    print(f"CSV → {OUT_CSV} ({len(rows)} 行)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
