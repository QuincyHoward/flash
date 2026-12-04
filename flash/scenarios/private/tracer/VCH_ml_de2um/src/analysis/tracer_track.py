# -*- coding: utf-8 -*-
"""tracer_track — 五个 CH 示踪层的半高窗口与区域内物理量平均。

口径（用户定案，仿 SNBVTi2um_hot 但改为区域平均）：
  对每层 tarX 计算 w = dens * tarX；半高基准 ref = median(w | tarX>=0.5)；
  取 w >= 0.5*ref 的左右外缘（线性插值）得到窗口 [xl, xr]；
  在窗口内按单元宽度加权求各物理量平均值（非质心处插值）。
"""
from __future__ import annotations

import argparse
import csv
import multiprocessing as mp
from pathlib import Path

import numpy as np

import tracer_io

QUANTITIES = (
    ("dens", r"Mass density $\rho$ [g/cm$^3$]", False),
    ("dens_tar", r"Tracer $\rho\cdot Y$ [g/cm$^3$]", True),
    ("nele", r"Electron density $n_e$ [cm$^{-3}$]", True),
    ("tele_eV", r"Electron temperature $T_e$ [eV]", True),
    ("tion_eV", r"Ion temperature $T_i$ [eV]", True),
    ("trad_eV", r"Radiation temperature $T_r$ [eV]", True),
    ("pres_Mbar", r"Total pressure $p$ [Mbar]", True),
    ("pele_Mbar", r"Electron pressure $p_e$ [Mbar]", True),
    ("pion_Mbar", r"Ion pressure $p_i$ [Mbar]", True),
    ("zbar", r"Mean ionization $\bar{Z}$", False),
    ("width_um", r"Tracer FWHM width [µm]", True),
)
CSV_COLS = (["chk", "t_ns", "tar", "xl_um", "xr_um", "xc_um", "ref"]
            + [q[0] for q in QUANTITIES])

# 扩展列：prad 压力、能量密度平均、窗口能量积分（不覆盖旧 QUANTITIES，保持兼容）
EXT_QUANTITIES = (
    ("prad_Mbar", r"Radiation pressure $p_r$ [Mbar]", True),
    ("rho_eele", r"Electron energy density $\rho e_e$ [erg/cm$^3$]", True),
    ("rho_eion", r"Ion energy density $\rho e_i$ [erg/cm$^3$]", True),
    ("rho_erad", r"Radiation energy density $\rho e_r$ [erg/cm$^3$]", True),
    ("rho_eint", r"Internal energy density $\rho e_{int}$ [erg/cm$^3$]", True),
    ("rho_ener", r"Total energy density $\rho e$ [erg/cm$^3$]", True),
    ("E_eele", r"$E_e=\int\rho e_e dx$ [erg/cm$^2$]", False),
    ("E_eion", r"$E_i=\int\rho e_i dx$ [erg/cm$^2$]", False),
    ("E_rad", r"$E_r=\int\rho e_r dx$ [erg/cm$^2$]", False),
    ("E_eint", r"$E_{int}=\int\rho e_{int} dx$ [erg/cm$^2$]", False),
    ("E_ener", r"$E_{tot}=\int\rho e dx$ [erg/cm$^2$]", False),
)
EXT_CSV_COLS = CSV_COLS + [q[0] for q in EXT_QUANTITIES]


def fwhm_window(x_um: np.ndarray, w: np.ndarray,
                tar_fraction: np.ndarray) -> tuple[float, float, float]:
    """返回 (左缘, 右缘, 半高基准) [µm]；无有效半高点时为 (nan, nan, ref)。"""
    x_um = np.asarray(x_um)
    w = np.asarray(w)
    bulk = np.asarray(tar_fraction) >= 0.5
    ref = float(np.median(w[bulk])) if bulk.any() else float(np.max(w))
    if not np.isfinite(ref) or ref <= 0:
        return float("nan"), float("nan"), ref
    half = 0.5 * ref
    above = np.flatnonzero(w >= half)
    if above.size == 0:
        return float("nan"), float("nan"), ref
    i0, i1 = int(above[0]), int(above[-1])
    xl = float(x_um[0]) if i0 == 0 else _interp_edge(x_um, w, i0 - 1, i0, half)
    xr = (float(x_um[-1]) if i1 == len(x_um) - 1
          else _interp_edge(x_um, w, i1 + 1, i1, half))
    return xl, xr, ref


def _interp_edge(x_um: np.ndarray, w: np.ndarray,
                 ia: int, ib: int, level: float) -> float:
    a, b = w[ia], w[ib]
    if b == a:
        return float(x_um[ib])
    return float(x_um[ia] + (level - a) / (b - a) * (x_um[ib] - x_um[ia]))


def centroid(x_um: np.ndarray, w: np.ndarray, xl: float, xr: float) -> float:
    """窗口内 dens·tarX 加权质心 [µm]，仅作诊断输出。"""
    if not (np.isfinite(xl) and np.isfinite(xr)):
        return float("nan")
    m = (x_um >= xl) & (x_um <= xr) & (w > 0)
    if not m.any():
        return float("nan")
    return float(np.sum(x_um[m] * w[m]) / np.sum(w[m]))


def window_mean(x_um: np.ndarray, values: np.ndarray, widths: np.ndarray,
                xl: float, xr: float) -> float:
    """窗口 [xl,xr] 内按单元宽度加权的物理量平均；空窗返回 nan。"""
    if not (np.isfinite(xl) and np.isfinite(xr)):
        return float("nan")
    m = (x_um >= xl) & (x_um <= xr) & np.isfinite(values)
    if not m.any():
        return float("nan")
    return float(np.average(values[m], weights=widths[m]))


def window_integral(values_erg_cm3: np.ndarray, widths_um: np.ndarray,
                    x_um: np.ndarray, xl: float, xr: float) -> float:
    """∫ρ·e dx [erg/cm²]：能量密度(erg/cm³) × 宽度(µm→cm)。

    用户口径：比能 erg/g 必须乘 ρ 后积分；漏乘 ρ 是历史事故。
    """
    if not (np.isfinite(xl) and np.isfinite(xr)):
        return float("nan")
    m = (x_um >= xl) & (x_um <= xr) & np.isfinite(values_erg_cm3)
    if not m.any():
        return float("nan")
    return float(np.sum(values_erg_cm3[m] * widths_um[m] * 1e-4))


def sample_one(pstr: str, extended: bool = False,
               targets: tuple[str, ...] = tracer_io.TARGETS) -> list[dict]:
    """单帧 → 每 tar 一行；extended=True 时附 prad 与能量积分列。

    targets 可切换为 VTiOld2 的 ("targ",)；此时 CSV 的 tar 列写目标物种名。
    """
    # 自定义 targets（如 VTiOld2 的 targ）需显式加入读取列表
    vars_needed = list(tracer_io.CORE_VARS)
    for t in targets:
        if t not in vars_needed:
            vars_needed.append(t)
    fr = tracer_io.read_frame(Path(pstr), vars_needed)
    d = tracer_io.derived(fr, targets=targets)
    x = fr["x"]
    dx = fr["cell_widths"]
    rows: list[dict] = []
    for tar in targets:
        if tar not in fr or f"dens_{tar}" not in d:
            continue
        w = d[f"dens_{tar}"]
        xl, xr, ref = fwhm_window(x, w, fr[tar])
        fields = {
            "dens": fr["dens"],
            "dens_tar": w,
            "nele": d["nele"],
            "tele_eV": d["tele_eV"],
            "tion_eV": d["tion_eV"],
            "trad_eV": d["trad_eV"],
            "pres_Mbar": d["pres_Mbar"],
            "pele_Mbar": d["pele_Mbar"],
            "pion_Mbar": d["pion_Mbar"],
            "zbar": d["zbar"],
        }
        row = {
            "chk": Path(pstr).name,
            "t_ns": fr["time"] * 1e9,
            "tar": tar,
            "xl_um": xl,
            "xr_um": xr,
            "xc_um": centroid(x, w, xl, xr),
            "ref": ref,
        }
        for key, arr in fields.items():
            row[key] = window_mean(x, arr, dx, xl, xr)
        row["width_um"] = xr - xl if np.isfinite(xl) and np.isfinite(xr) else float("nan")
        if extended:
            if "prad_Mbar" in d:
                row["prad_Mbar"] = window_mean(x, d["prad_Mbar"], dx, xl, xr)
            for e in tracer_io.ENERGY_VARS:
                key = f"rho_{e}"
                if key in d:
                    row[key] = window_mean(x, d[key], dx, xl, xr)
                    row[f"E_{'rad' if e == 'erad' else e}"] = window_integral(
                        d[key], dx, x, xl, xr)
        rows.append(row)
    return rows


def _sample_ext_worker(pstr: str) -> list[dict]:
    """multiprocessing 入口（Windows spawn 可 pickle 的顶层函数）。"""
    return sample_one(pstr, extended=True)


def run_series(files: list[Path], workers: int = 8,
               out_csv: Path | None = None, extended: bool = False) -> Path:
    """并行逐帧处理，输出长表 CSV（每行 = 一帧 × 一个 tar）。"""
    out_csv = out_csv or (tracer_io.DATA_DIR / (
        "tracer_series_ext.csv" if extended else "tracer_series.csv"))
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    cols = EXT_CSV_COLS if extended else CSV_COLS
    worker = _sample_ext_worker if extended else sample_one
    with mp.Pool(workers) as pool:
        nested = pool.map(worker, [str(p) for p in files], chunksize=4)
    rows = [r for group in nested for r in group]
    rows.sort(key=lambda r: (r["t_ns"], r["tar"]))
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{r[k]:.8g}" if isinstance(r[k], float) else r[k])
                        for k in cols})
    return out_csv


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", type=Path, default=None,
                    help="只处理某个 run_NNNNNN 目录；默认扫描全部 run_*")
    ap.add_argument("--out", type=Path, default=None, help="输出 CSV 路径")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--extended", action="store_true",
                    help="输出含 prad/能量积分的 tracer_series_ext.csv")
    args = ap.parse_args()

    files = tracer_io.list_chk(args.run_dir)
    if not files:
        print("未找到 chk 文件")
        return 2
    print(f"读取 {len(files)} 帧 chk，workers={args.workers}")
    out = run_series(files, workers=args.workers, out_csv=args.out,
                     extended=args.extended)
    print(f"CSV → {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
