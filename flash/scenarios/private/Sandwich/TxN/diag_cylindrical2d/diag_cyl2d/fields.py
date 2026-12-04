"""字段口径：逐格派生后再截取放大窗口，不做先平均后派生。"""
from __future__ import annotations

import numpy as np

from . import config
from .paths import DIAG_PY  # noqa: F401  确保 txn_diag 可导入
from txn_diag import raw_chk  # noqa: E402

FIELD_LABELS = {
    "tele_eV": "tele [eV]",
    "nele": "nele [cm^-3]",
    "zbar": "zbar [-]",
    "dens": "dens [g/cm^3]",
    "dens_targ": "dens_targ [g/cm^3]",
    "dens_poly": "dens_poly [g/cm^3]",
}
FIELD_NOTES = {
    "tele_eV": "原生 tele[K] / 11604.518",
    "nele": "ye * dens * NA",
    "zbar": "ye / sumy（sumy<=0 置 0）",
    "dens": "FLASH 原生总密度",
    "dens_targ": "dens * targ（Si 组分密度）",
    "dens_poly": "dens * poly（CH 组分密度，本地派生）",
}


def derive_fields(base: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """复用 txn_diag 的逐格派生，并本地补 dens_poly。"""
    out = raw_chk.derive_cells(base)
    if "dens" not in base or "poly" not in base:
        raise KeyError("chk 缺少 dens 或 poly 场，无法派生组分密度")
    out["dens"] = np.asarray(base["dens"], dtype=np.float64)
    out["dens_poly"] = out["dens"] * np.asarray(base["poly"], dtype=np.float64)
    return {name: np.asarray(out[name], dtype=np.float64) for name in config.FIELDS}


def window_mask(blocks: dict) -> np.ndarray:
    return (np.abs(blocks["x_um"] - config.BAND_X_UM) <= config.HALF_X_UM) & (
        np.abs(blocks["y_um"]) <= config.HALF_AXIAL_UM)


def thin(values: np.ndarray, max_points: int = config.MAX_SCATTER_POINTS) -> np.ndarray:
    a = np.asarray(values)
    if a.size <= max_points:
        return np.ones(a.size, dtype=bool)
    stride = int(np.ceil(a.size / max_points))
    mask = np.zeros(a.size, dtype=bool)
    mask[::stride] = True
    return mask
