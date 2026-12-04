"""原始 chk 读取层：优先复用 output_pro，yt 只用于带状选区/分箱复现。"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import numpy as np

from . import definitions as defs
from .paths import CORE_DIR, ensure_repo_path

ensure_repo_path()

from flash.output_pro.hdf5pro import (  # noqa: E402
    DataCalculator,
    FlashHDF5File,
    electron_degeneracy_parameter,
    ion_coupling_parameter,
)

_CORE_CACHE: dict[str, Any] = {}


def load_core(name: str):
    """导入一维 InterfaceEvolution/core 模块，复用权威定义（保留包内相对导入）。"""
    if name not in _CORE_CACHE:
        ensure_repo_path()
        _CORE_CACHE[name] = importlib.import_module(f"core.{name}")
    return _CORE_CACHE[name]


def frame_time(path: Path | str) -> float:
    """用 output_pro 读取单帧仿真时间 [s]。"""
    ff = FlashHDF5File(str(path))
    try:
        return float(ff.simulation_time)
    finally:
        ff.close()


def read_1d_frame(path: Path | str) -> dict:
    """一维逐格派生：chk_io 内部调用 output_pro 的 Γ/Θ 函数。"""
    return load_core("chk_io").read_frame(Path(path))


def derive_cells(base: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """在一个格元数组字典上逐格派生；输入均为 FLASH 原生 CGS/K 单位。

    派生顺序与一维 chk_io.py:81-86 一致；zbar 使用一维的除零保护。
    """
    calc = DataCalculator(dict(base))
    dens = np.asarray(base["dens"], dtype=np.float64)
    poly = base.get("poly")
    dens_poly = dens * np.asarray(poly, dtype=np.float64) if poly is not None else np.full(dens.shape, np.nan)
    dens_targ = calc.compute("dens_targ")
    nele = calc.compute("nele")
    nion = calc.compute("nion")
    ye = np.asarray(base["ye"], dtype=np.float64)
    sumy = np.asarray(base["sumy"], dtype=np.float64)
    zbar = np.where(sumy > 0, ye / np.maximum(sumy, 1e-300), 0.0)
    tion = np.asarray(base["tion"], dtype=np.float64)
    tele = np.asarray(base["tele"], dtype=np.float64)
    gamma = ion_coupling_parameter(nion, tion, zbar)
    theta = electron_degeneracy_parameter(nele, tele)
    pres = base.get("pres")
    pres_mbar = (np.asarray(pres, dtype=np.float64) * 1.0e-12
                 if pres is not None else np.full(tele.shape, np.nan, dtype=np.float64))
    return {
        "dens_targ": np.asarray(dens_targ, dtype=np.float64),
        "dens_poly": np.asarray(dens_poly, dtype=np.float64),
        "nele": np.asarray(nele, dtype=np.float64),
        "nion": np.asarray(nion, dtype=np.float64),
        "zbar": np.asarray(zbar, dtype=np.float64),
        "Gamma_i": np.asarray(gamma, dtype=np.float64),
        "Theta_e": np.asarray(theta, dtype=np.float64),
        # tele_eV / pres_Mbar 只是同一格元的单位换算，不改变“先逐格后平均”的顺序
        "tele_eV": tele * defs.K2EV,
        "pres_Mbar": pres_mbar,
        # log10(ne) 也先逐格计算，再求区域平均/标准差
        "log10_nele": np.log10(np.maximum(nele, 1.0e-30)),
    }


def read_2d_blocks(path: Path | str, variables: tuple[str, ...] | None = None) -> dict:
    """用 output_pro 读取二维叶块、bbox、refine level 并重建逐格坐标。"""
    ff = FlashHDF5File(str(path))
    try:
        names = tuple(variables or defs.RAW_FIELDS)
        fields: dict[str, np.ndarray] = {}
        for name in names:
            if name in ff.varnames:
                fields[name] = ff.read_var(name).astype(np.float64)
        bbox = np.asarray(ff.read_dataset("bounding box"))
        node = np.asarray(ff.read_dataset("node type")).ravel()
        refine = np.asarray(ff.read_dataset("refine level")).ravel()
        leaf = node == 1
        nx, ny = int(ff.nx), int(ff.ny)
        coord = ff.coordinate_system
        t_s = float(ff.simulation_time)
    finally:
        ff.close()

    x0, x1 = bbox[leaf, 0, 0], bbox[leaf, 0, 1]
    y0, y1 = bbox[leaf, 1, 0], bbox[leaf, 1, 1]
    dx = (x1 - x0) / nx
    dy = (y1 - y0) / ny
    gx = x0[:, None] + dx[:, None] * (np.arange(nx) + 0.5)   # (nleaf, nx)
    gy = y0[:, None] + dy[:, None] * (np.arange(ny) + 0.5)   # (nleaf, ny)
    # 与 (nb, ny, nx) 的 flatten 顺序一致：y 外层、x 内层
    x_cell = np.tile(gx, (1, ny)).ravel()
    y_cell = np.repeat(gy, nx, axis=1).ravel()

    fields = {k: v[leaf].astype(np.float64).ravel() for k, v in fields.items()}
    volume = np.repeat(dx * dy, nx * ny)
    if "cylindrical" in str(coord):
        volume = volume * 2.0 * np.pi * np.tile(gx, (1, ny)).ravel()

    return {
        "time_s": t_s,
        "coordinate_system": coord,
        "x_um": x_cell * 1.0e4,
        "y_um": y_cell * 1.0e4,
        "dx_cm": np.repeat(dx, nx * ny),
        "dy_cm": np.repeat(dy, nx * ny),
        "volume_cm3": volume,
        "refine_level": np.repeat(refine[leaf], nx * ny),
        "nblocks_leaf": int(leaf.sum()),
        "ncells": int(leaf.sum() * nx * ny),
        "fields": fields,
    }


def open_yt(path: Path | str):
    import yt

    yt.funcs.mylog.setLevel(50)
    return yt.load(str(path))


def band_arrays(ds, scene: str, band_x_um: float) -> dict:
    """复现 ds.box(x0±5 µm)：取出带内逐格坐标、cell_volume 与原始场。"""
    left = ds.domain_left_edge.copy()
    right = ds.domain_right_edge.copy()
    left[0] = ds.quan(band_x_um - defs.BAND_HALF_UM, "um").to("code_length")
    right[0] = ds.quan(band_x_um + defs.BAND_HALF_UM, "um").to("code_length")
    band = ds.box(left, right)
    axial_field = defs.AXIAL_FIELD_BY_SCENE[scene]

    out: dict[str, Any] = {
        "band": band,
        "axial_field": axial_field,
        "axial_um": np.asarray(band[axial_field].to("um").d, dtype=np.float64),
        "transverse_um": np.asarray(band[defs.TRANSVERSE_FIELD_BY_SCENE[scene]].to("um").d, dtype=np.float64),
        "volume_cm3": np.asarray(band[("flash", "cell_volume")].to("cm**3").d, dtype=np.float64),
    }
    available = set(band.ds.derived_field_list)
    for name in defs.RAW_FIELDS:
        key = ("flash", name)
        if key in available:
            out[name] = np.asarray(band[key].d, dtype=np.float64)
    try:
        out["grid_level"] = np.asarray(band[("index", "grid_level")].d, dtype=np.int64)
    except Exception:
        out["grid_level"] = np.full(out["axial_um"].size, -1, dtype=np.int64)
    return out


def legacy_profile(band, axial_field, n_bins: int):
    """按旧脚本复现 yt.create_profile：返回 profile 与分箱中心。"""
    import yt

    available = set(band.ds.derived_field_list)
    fields = [("flash", v) for v in defs.RAW_FIELDS if ("flash", v) in available]
    prof = yt.create_profile(
        band,
        [axial_field],
        fields=fields,
        n_bins=n_bins,
        weight_field=("flash", "cell_volume"),
        accumulation=False,
    )
    return prof, np.asarray(prof.x.to("um").d, dtype=np.float64)
