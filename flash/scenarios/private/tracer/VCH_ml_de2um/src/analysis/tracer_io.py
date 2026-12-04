# -*- coding: utf-8 -*-
"""tracer_io — VCH_ml_de2um 的 chk 读取与派生量（供示踪层轨迹分析共用）。

参考 SNBVTi2um_hot/scripts/analysis/snb_io.py，但：
  * 不依赖其它场景包；
  * 自动扫描 flash_output/outputfiles/run_*/ 全部 chk；
  * 显式重建逐格单元宽度，供半高窗口内的加权区域平均使用。
"""
from __future__ import annotations

import multiprocessing as mp
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SCEN = HERE.parents[1]                       # .../VCH_ml_de2um
RUNS_ROOT = SCEN / "flash_output" / "outputfiles"
DATA_DIR = HERE / "data"
FIG_DIR = HERE / "figures"

TARGETS = ("tar1", "tar2", "tar3", "tar4", "tar6")
# 压力/比能变量：FLASH 比能 erg/g，能量密度 = dens*e [erg/cm^3]，
# 窗口能量积分 E = Σρ·e·Δx(cm) [erg/cm^2]（见 FLASH物理量说明.md §2.7/§3.8）
ENERGY_VARS = ("eele", "eion", "erad", "eint", "ener")
CORE_VARS = ["dens", "tele", "tion", "trad", "pres", "pele", "pion", "prad",
             "ye", "sumy"] + list(ENERGY_VARS) + list(TARGETS)

KB_EV = 8.617333262145e-5                    # eV/K
NA = 6.02214076e23                           # 1/mol


def list_chk(run_dir: Path | None = None) -> list[Path]:
    """按时间顺序返回所有 chk（默认扫描全部 run_* 目录）。"""
    if run_dir is not None:
        return sorted(Path(run_dir).glob("*hdf5_chk_*"))
    files: list[Path] = []
    for d in sorted(RUNS_ROOT.glob("run_*")):
        files.extend(sorted(d.glob("*hdf5_chk_*")))
    return sorted(files, key=lambda p: (p.parent.name, p.name))


def read_frame(path: Path, vars_needed: list[str] | None = None) -> dict:
    """读单帧 chk：块按坐标排序展平，重建逐格 x 与 cell_widths [µm]。"""
    import h5py
    path = Path(path)
    vars_needed = list(vars_needed or CORE_VARS)
    with h5py.File(path, "r") as f:
        vn = [str(n).strip("[]b' ").strip() for n in f["unknown names"][()]]
        present = [v for v in vars_needed if v in vn]
        # ★ AMR chk 同时含叶块与非叶块，且不同 level 块尺寸不同。
        #   参考 snb_io.py 的 +ug 统一 dx 假设不成立：只取 node_type==1，
        #   逐块用自身 block size 重建 cell 中心。
        leaf = np.asarray(f["node type"]).ravel() == 1
        coords = np.asarray(f["coordinates"])[:, 0][leaf]
        bsize = np.asarray(f["block size"])[:, 0][leaf]
        t = float("nan")
        dt_val = float("nan")
        for r in f["real scalars"][()]:
            nm = r["name"]
            nm = nm.decode().strip() if isinstance(nm, bytes) else str(nm).strip()
            if nm == "time":
                t = float(r["value"])
            elif nm == "dt":
                dt_val = float(r["value"])
            if np.isfinite(t) and np.isfinite(dt_val):
                break
        out: dict = {"time": t, "dt": dt_val,
                     "vars_present": vn, "missing": []}
        nx = None
        for v in present:
            d = np.asarray(f[v])[leaf]
            if nx is None:
                nx = d.shape[-1]
            out[v] = d.reshape(-1).astype(np.float64)
        out["missing"] = [v for v in vars_needed if v not in present]
        xs = np.concatenate([coords[i] + bsize[i] / nx * (np.arange(nx) + 0.5)
                             for i in range(len(coords))])
        widths = np.concatenate([np.full(nx, bsize[i] / nx)
                                 for i in range(len(coords))])
        order = np.argsort(xs, kind="stable")
        for v in present:
            out[v] = out[v][order]
        out["x"] = xs[order] * 1e4                 # cm → µm
        out["cell_widths"] = widths[order] * 1e4
    return out


def derived(fr: dict, targets: tuple[str, ...] = TARGETS) -> dict:
    """派生量：温度 eV、压力 Mbar、nele、zbar、dens_tarX、能量密度 ρ·e。

    targets 可覆盖为 VTiOld2 的 ("targ",)。缺失变量自动跳过，保持兼容。
    """
    dens = fr["dens"]
    d = {
        "tele_eV": fr["tele"] * KB_EV,
        "tion_eV": fr["tion"] * KB_EV,
        "trad_eV": fr["trad"] * KB_EV,
        "pres_Mbar": fr["pres"] / 1e12,
        "pele_Mbar": fr["pele"] / 1e12,
        "pion_Mbar": fr["pion"] / 1e12,
        "nele": fr["ye"] * dens * NA,
        "zbar": np.where(fr["sumy"] > 1e-12,
                         fr["ye"] / np.maximum(fr["sumy"], 1e-30), 0.0),
    }
    if "prad" in fr:
        d["prad_Mbar"] = fr["prad"] / 1e12
    for e in ENERGY_VARS:
        if e in fr:
            d[f"rho_{e}"] = dens * fr[e]        # erg/cm^3
    for tar in targets:
        if tar in fr:
            d[f"dens_{tar}"] = dens * fr[tar]
    return d


def _time_worker(pstr: str) -> tuple[str, float]:
    import h5py
    with h5py.File(pstr, "r") as f:
        arr = f["real scalars"][()]
    t = float("nan")
    for r in arr:
        nm = r["name"]
        nm = nm.decode().strip() if isinstance(nm, bytes) else str(nm).strip()
        if nm == "time":
            t = float(r["value"])
            break
    return Path(pstr).name, t


def scan_times(files: list[Path], workers: int = 8) -> np.ndarray:
    """并行读 chk 时间轴 [ns]，与 files 顺序一致。"""
    with mp.Pool(workers) as pool:
        res = pool.map(_time_worker, [str(p) for p in files], chunksize=8)
    return np.array([t * 1e9 for _, t in res])
