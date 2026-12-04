"""放大窗口绘图：统一固定对数色标，IDW 连续插值后输出平滑彩图。"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from . import config  # noqa: E402
from .fields import FIELD_LABELS, thin  # noqa: E402


def _range_from_values(values: np.ndarray) -> tuple[float, float]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v) & (v > 0)]
    if v.size == 0:
        return 1.0e-12, 1.0
    lo = max(float(np.percentile(v, config.PERCENTILES[0])), 1.0e-12)
    hi = max(float(np.percentile(v, config.PERCENTILES[1])), lo * 1.01)
    return lo, hi


def scales_from_samples(samples: list[dict]) -> dict:
    """由抽样帧估计每个物理量的全局固定色标。"""
    scales: dict = {}
    for field in config.FIELDS:
        chunks = [s[field] for s in samples if field in s]
        values = np.concatenate(chunks) if chunks else np.array([], dtype=float)
        lo, hi = _range_from_values(values)
        scales[field] = {"vmin": lo, "vmax": hi}
    scales["_meta"] = {
        "percentiles": list(config.PERCENTILES),
        "sample_stride": config.COLOR_SAMPLE_STRIDE,
        "n_samples": len(samples),
        "window_um": [config.BAND_X_UM - config.HALF_X_UM, config.BAND_X_UM + config.HALF_X_UM,
                      -config.HALF_AXIAL_UM, config.HALF_AXIAL_UM],
        "render": f"IDW k={config.IDW_NEIGHBORS}, gaussian sigma={config.SMOOTH_SIGMA}, "
                  f"grid={config.GRID_NX}x{config.GRID_NY}",
    }
    return scales


def _continuous_grid(xx: np.ndarray, yy: np.ndarray, values: np.ndarray,
                     vmin: float, vmax: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """把 AMR 叶块格元插值为规则网格上的连续场（在 log 空间做 IDW）。"""
    x0 = config.BAND_X_UM - config.HALF_X_UM
    x1 = config.BAND_X_UM + config.HALF_X_UM
    gx = np.linspace(x0, x1, config.GRID_NX)
    gy = np.linspace(-config.HALF_AXIAL_UM, config.HALF_AXIAL_UM, config.GRID_NY)
    xx_grid, yy_grid = np.meshgrid(gx, gy)
    if values.size == 0:
        return xx_grid, yy_grid, np.full(xx_grid.shape, np.nan)

    tree = cKDTree(np.column_stack((xx, yy)))
    dist, idx = tree.query(
        np.column_stack((xx_grid.ravel(), yy_grid.ravel())), k=config.IDW_NEIGHBORS)
    dist = np.atleast_2d(dist)
    idx = np.atleast_2d(idx)
    weights = 1.0 / np.maximum(dist, 1.0e-12) ** 2
    weights /= weights.sum(axis=1, keepdims=True)

    log_values = np.log10(np.clip(values, vmin, vmax))
    image = np.sum(weights * log_values[idx], axis=1).reshape(xx_grid.shape)
    if config.SMOOTH_SIGMA > 0:
        image = gaussian_filter(image, sigma=config.SMOOTH_SIGMA, mode="nearest")
    image = np.clip(10.0 ** image, vmin, vmax)
    return xx_grid, yy_grid, image


def render_one(scene: str, index: int, time_s: float, sample: dict, field: str,
               scale: dict, path, autoscale: bool = False) -> None:
    """画单帧单物理量的局部放大连续彩图（output_pro 原始叶块，无 yt 选区）。"""
    keep = thin(sample[field])
    values = np.asarray(sample[field], dtype=float)[keep]
    xx = np.asarray(sample["x_um"], dtype=float)[keep]
    yy = np.asarray(sample["y_um"], dtype=float)[keep]
    ok = np.isfinite(values) & (values > 0)
    values, xx, yy = values[ok], xx[ok], yy[ok]

    if autoscale:
        vmin, vmax = _range_from_values(values)
    else:
        vmin, vmax = float(scale["vmin"]), float(scale["vmax"])
    norm = LogNorm(vmin=vmin, vmax=vmax)

    xx_grid, yy_grid, image = _continuous_grid(xx, yy, values, vmin, vmax)
    fig, ax = plt.subplots(figsize=config.FIG_SIZE)
    if np.isfinite(image).any():
        ax.pcolormesh(xx_grid, yy_grid, image, norm=norm, cmap="viridis",
                      shading="auto", rasterized=True)
    ax.add_patch(Rectangle((config.BAND_X_UM - config.BAND_HALF_UM, -config.HALF_AXIAL_UM),
                           2 * config.BAND_HALF_UM, 2 * config.HALF_AXIAL_UM,
                           fill=False, edgecolor="red", lw=1.2, ls="--"))
    ax.set_xlim(config.BAND_X_UM - config.HALF_X_UM, config.BAND_X_UM + config.HALF_X_UM)
    ax.set_ylim(-config.HALF_AXIAL_UM, config.HALF_AXIAL_UM)
    cylindrical = "cylindrical" in scene
    ax.set_xlabel("radius [µm]" if cylindrical else "x [µm]")
    ax.set_ylabel("z [µm]" if cylindrical else "y [µm]")
    ax.set_title(f"{scene.replace('SandwichTxN_', '')} chk {index:04d} "
                 f"t={time_s * 1.0e9:.3f} ns  {FIELD_LABELS[field]}"
                 f"{' (per-frame scale)' if autoscale else ''}")
    ax.grid(alpha=0.2)
    fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis"), ax=ax,
                 shrink=0.85, label=FIELD_LABELS[field])
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=config.PNG_DPI)
    plt.close(fig)
