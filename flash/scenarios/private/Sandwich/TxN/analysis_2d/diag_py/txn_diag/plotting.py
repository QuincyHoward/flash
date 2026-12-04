"""Notebook 用图：原始 chk 叠加选区、逐格 vs 带状、AMR 与四场景对比。"""
from __future__ import annotations

import csv
import warnings
from functools import lru_cache

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from . import bands, definitions as defs, metrics, raw_chk
from .paths import CACHE_DIR, FIGURE_DIR, SCENES, list_chk, scene_chk_dir

SCENE_COLORS = {
    "SandwichTxN_cartesian2d": "tab:blue",
    "SandwichTxN_cartesian2d_one": "tab:orange",
    "SandwichTxN_cylindrical2d": "tab:green",
    "SandwichTxN_cylindrical2d_one": "tab:red",
}
BAND_STYLES = ("-", "--", ":", "-.")


def _thin(a: np.ndarray, max_points: int = 120_000) -> np.ndarray:
    a = np.asarray(a)
    if a.size <= max_points:
        return np.ones(a.size, dtype=bool)
    stride = int(np.ceil(a.size / max_points))
    mask = np.zeros(a.size, dtype=bool)
    mask[::stride] = True
    return mask


def _band_rectangles(ax, axial_min: float, axial_max: float, only_band: float | None = None,
                     color: str = "white") -> None:
    xs = (only_band,) if only_band is not None else defs.BANDS_UM
    for x0 in xs:
        ax.add_patch(Rectangle((x0 - defs.BAND_HALF_UM, axial_min),
                               2 * defs.BAND_HALF_UM, axial_max - axial_min,
                               fill=False, edgecolor=color, lw=1.4, ls="--"))
        ax.text(x0, axial_min + 0.04 * (axial_max - axial_min), f"{int(x0)}",
                color=color, fontsize=8, ha="center")


def _lognorm(values: np.ndarray) -> LogNorm:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v) & (v > 0)]
    if v.size == 0:
        return LogNorm(vmin=1e-12, vmax=1.0)
    lo = max(float(np.percentile(v, 0.5)), 1e-12)
    hi = max(float(np.percentile(v, 99.5)), lo * 1.01)
    return LogNorm(vmin=lo, vmax=hi)


def raw_field_map(scene: str, idx: int = 0, field: str = "dens"):
    """从原始 chk 的 AMR 叶块画二维场（对数色标），并叠加四条 10 µm 带。"""
    path = list_chk(scene_chk_dir(scene))[idx]
    blocks = raw_chk.read_2d_blocks(path, variables=(field,))
    v = np.asarray(blocks["fields"][field], dtype=float)
    m = _thin(v)
    norm = _lognorm(v[m])
    fig, ax = plt.subplots(figsize=(10, 4.5))
    sc = ax.scatter(blocks["x_um"][m], blocks["y_um"][m],
                    c=np.clip(v[m], norm.vmin, norm.vmax), norm=norm,
                    cmap="viridis", s=1.2, rasterized=True)
    _band_rectangles(ax, float(blocks["y_um"].min()), float(blocks["y_um"].max()))
    ax.set_xlim(0 if "cylindrical" in scene else blocks["x_um"].min(), blocks["x_um"].max())
    ax.set_xlabel("radius [µm]" if "cylindrical" in scene else "x [µm]")
    ax.set_ylabel("z [µm]" if "cylindrical" in scene else "y [µm]")
    ax.set_title(f"{scene} chk {idx:04d} raw {field} (t={blocks['time_s']*1e9:.3f} ns, log color)")
    fig.colorbar(sc, ax=ax, label=f"{field} (log scale)")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"raw_map_{scene}_{field}_chk{idx:04d}.png", dpi=160)
    return fig


@lru_cache(maxsize=24)
def _detail(scene: str, idx: int, n_bins: int):
    path = list_chk(scene_chk_dir(scene))[idx]
    return bands.extract_frame(path, scene, n_bins=n_bins, with_detail=True)


def cells_vs_band_profile(scene: str, idx: int = 20, band_x: float = 125.0,
                          field: str = "tele_eV", n_bins: int = defs.N_BINS):
    """单时刻逐格散点与带状逐格派生后的加权均值 ± 标准差对比。"""
    data = _detail(scene, idx, n_bins)
    band = next(b for b in data["bands"] if b["band_x_um"] == band_x)
    d = band["detail"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    m = _thin(d[field])
    ax.scatter(d["axial_um"][m], d[field][m], s=1.0, alpha=0.25, color="0.5",
               label=f"raw cells in {int(band_x)}±5 µm band (thinned)")
    c = band["centers"]
    mean = band["profile"][field]
    std = band["stats"].get(f"std_{field}", np.full(c.size, np.nan))
    ax.plot(c, mean, color="tab:red", lw=1.4, label="per-cell derived → volume-weighted bin mean")
    ok = np.isfinite(mean) & np.isfinite(std)
    ax.fill_between(c[ok], mean[ok] - std[ok], mean[ok] + std[ok], color="tab:red", alpha=0.2)
    ax.set_xlim(-10, 10)
    ax.set_xlabel("axial coordinate [µm]")
    ax.set_ylabel(field)
    ax.set_title(f"{scene} chk {idx:04d}: raw cells vs band profile ({field})")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"cells_vs_profile_{scene}_{field}_chk{idx:04d}.png", dpi=160)
    return fig


def cells_vs_profile_multitime(scene: str, idxs: tuple[int, ...], fields: tuple[str, ...] = ("tele_eV", "nele", "dens"),
                               band_x: float = 125.0, n_bins: int = defs.N_BINS,
                               xlim: tuple[float, float] = (-10.0, 10.0)):
    """多时刻逐格散点 vs 带状均值：同一物理量的所有时刻共用线性 y 轴。"""
    idxs = tuple(int(i) for i in idxs)
    prepared = {}
    for field in fields:
        panels = []
        pools = []
        for idx in idxs:
            data = _detail(scene, idx, n_bins)
            band = next(b for b in data["bands"] if b["band_x_um"] == band_x)
            d = band["detail"]
            win = (d["axial_um"] >= xlim[0]) & (d["axial_um"] <= xlim[1])
            vals = np.asarray(d[field], dtype=float)
            m = win & np.isfinite(vals)
            thin = _thin(vals[m], max_points=20_000)
            yy, vv = d["axial_um"][m][thin], vals[m][thin]
            mean = np.asarray(band["profile"][field], dtype=float)
            std = np.asarray(band["stats"].get(f"std_{field}", np.full(band["centers"].size, np.nan)), dtype=float)
            cx = band["centers"]
            ok = (cx >= xlim[0]) & (cx <= xlim[1]) & np.isfinite(mean)
            panels.append((data, yy, vv, cx[ok], mean[ok], std[ok]))
            pool = np.concatenate([vv[np.isfinite(vv)],
                                   mean[ok][np.isfinite(mean[ok])],
                                   (mean[ok] + std[ok])[np.isfinite(std[ok])]])
            pools.append(pool)
        all_v = np.concatenate(pools) if pools else np.array([])
        all_v = all_v[np.isfinite(all_v)]
        if all_v.size:
            lo = min(0.0, float(np.percentile(all_v, 0.5)))
            hi = max(float(np.percentile(all_v, 99.5)), lo + 1e-12)
            ylim = (lo, hi * 1.05 + 1e-12)
        else:
            ylim = (0.0, 1.0)
        prepared[field] = (panels, ylim)

    fig, axes = plt.subplots(len(fields), len(idxs), figsize=(3.3 * len(idxs), 3.0 * len(fields)),
                             sharex=True, sharey=False, squeeze=False)
    for r, field in enumerate(fields):
        panels, ylim = prepared[field]
        for cidx, (data, yy, vv, cx, mean, std) in enumerate(panels):
            ax = axes[r][cidx]
            ax.scatter(yy, vv, s=0.8, alpha=0.18, color="0.45", rasterized=True)
            ax.plot(cx, mean, color="tab:red", lw=1.2)
            fill = np.isfinite(std)
            if fill.any():
                ax.fill_between(cx[fill], mean[fill] - std[fill], mean[fill] + std[fill],
                                color="tab:red", alpha=0.18)
            ax.set_ylim(*ylim)  # 同一行共用同一线性 y 范围
            ax.set_xlim(*xlim)
            ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
            ax.grid(alpha=0.2)
            if r == 0:
                ax.set_title(f"t={data['time_s']*1e9:.2f} ns")
            if cidx == 0:
                ax.set_ylabel(f"{field}\n(shared linear y)")
            if r == len(fields) - 1:
                ax.set_xlabel("axial [µm]")
    fig.suptitle(f"{scene} band x/r={int(band_x)} µm: multi-time cells vs per-cell-derived band mean ±1σ")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"cells_vs_profile_multitime_{scene}_x{int(band_x)}um.png", dpi=160)
    return fig


def raw_vs_box_zoom(scene: str, idx: int, band_x: float = 125.0,
                    fields: tuple[str, ...] = ("nele", "tele_eV", "zbar"),
                    half_x: float = 25.0, half_axial: float = 12.0):
    """局部放大：output_pro 原始叶块逐格派生 vs yt ds.box 选中的格元。"""
    path = list_chk(scene_chk_dir(scene))[idx]
    blocks = raw_chk.read_2d_blocks(
        path, variables=("dens", "ye", "sumy", "tele", "tion", "targ"))
    raw_derived = raw_chk.derive_cells(blocks["fields"])
    raw_all = {**blocks["fields"], **raw_derived}

    ds = raw_chk.open_yt(path)
    ba = raw_chk.band_arrays(ds, scene, band_x)
    box_derived = raw_chk.derive_cells(ba)
    box_all = {**ba, **box_derived}

    xlabel = "radius [µm]" if "cylindrical" in scene else "x [µm]"
    ylabel = "z [µm]" if "cylindrical" in scene else "y [µm]"
    fig, axes = plt.subplots(len(fields), 2, figsize=(11, 3.1 * len(fields)), squeeze=False)
    for r, field in enumerate(fields):
        for c, (label, src, xv, yv) in enumerate((
            ("output_pro raw leaf cells (all)", raw_all, blocks["x_um"], blocks["y_um"]),
            ("yt ds.box selected cells (±5 µm)", box_all, ba["transverse_um"], ba["axial_um"]),
        )):
            ax = axes[r][c]
            m = (np.abs(xv - band_x) <= half_x) & (np.abs(yv) <= half_axial)
            v = np.asarray(src[field], dtype=float)[m]
            xx, yy = xv[m], yv[m]
            m2 = np.isfinite(v) & (v > 0)
            thin = _thin(v[m2], max_points=30_000)
            norm = _lognorm(v[m2])
            ax.scatter(xx[m2][thin], yy[m2][thin], c=np.clip(v[m2][thin], norm.vmin, norm.vmax),
                       norm=norm, cmap="viridis", s=2.0, alpha=0.8)
            ax.add_patch(Rectangle((band_x - defs.BAND_HALF_UM, -half_axial),
                                   2 * defs.BAND_HALF_UM, 2 * half_axial,
                                   fill=False, edgecolor="red", lw=1.2, ls="--"))
            ax.set_xlim(band_x - half_x, band_x + half_x)
            ax.set_ylim(-half_axial, half_axial)
            ax.set_ylabel(field + " (log)")
            ax.set_xlabel(xlabel if r == len(fields) - 1 else "")
            ax.set_title(label if r == 0 else "")
            ax.grid(alpha=0.2)
            fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap="viridis"), ax=ax, shrink=0.85)
    fig.suptitle(f"{scene} chk {idx:04d}: raw AMR vs yt ds.box zoom (derived per cell first)")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"raw_vs_box_zoom_{scene}_chk{idx:04d}.png", dpi=160)
    return fig


def amr_level_map(scene: str, idx: int = 20):
    path = list_chk(scene_chk_dir(scene))[idx]
    blocks = raw_chk.read_2d_blocks(path)
    m = _thin(blocks["refine_level"])
    fig, ax = plt.subplots(figsize=(10, 4.5))
    sc = ax.scatter(blocks["x_um"][m], blocks["y_um"][m], c=blocks["refine_level"][m],
                    cmap="plasma", s=1.2, rasterized=True)
    _band_rectangles(ax, float(blocks["y_um"].min()), float(blocks["y_um"].max()))
    ax.set_xlim(0 if "cylindrical" in scene else blocks["x_um"].min(), blocks["x_um"].max())
    ax.set_xlabel("radius [µm]" if "cylindrical" in scene else "x [µm]")
    ax.set_ylabel("z [µm]" if "cylindrical" in scene else "y [µm]")
    ax.set_title(f"{scene} chk {idx:04d}: AMR refine level of leaf cells")
    fig.colorbar(sc, ax=ax, label="refine level")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"amr_levels_{scene}_chk{idx:04d}.png", dpi=160)
    return fig


def bin_sensitivity(scene: str, idx: int = 20, band_x: float = 125.0,
                    n_bins_list: tuple[int, ...] = (201, 1001, 2001)):
    """不同轴向分箱数下的界面/峰值指标；用于判断结果是否依赖分箱尺度。

    返回 (fig, rows)，rows 列依次为 n_bins、Si size、peak Te、peak ne、x_c left。
    只改变分箱分辨率，不改变逐格派生公式。
    """
    rows = []
    for nb in n_bins_list:
        data = _detail(scene, idx, nb)
        band = next(b for b in data["bands"] if b["band_x_um"] == band_x)
        rows.append((nb, band["metrics"].get("si_size_l1090_um_yt1024",
                                             band["metrics"].get("si_size_l1090_um", float("nan"))),
                     band["metrics"]["tele_peak_eV"],
                     band["metrics"]["nele_peak_cmm3"], band["metrics"]["xc_left_um"]))
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.2))
    for ax, (j, label) in zip(axes, enumerate(("Si size L10-90 [µm]", "peak Te [eV]",
                                              "peak ne [cm^-3]", "x_c left [µm]"))):
        ax.plot([r[0] for r in rows], [r[j + 1] for r in rows], "o-")
        ax.set_xlabel("n_bins")
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
    fig.suptitle(f"{scene} chk {idx:04d} band x={int(band_x)} µm: bin sensitivity")
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / f"bin_sensitivity_{scene}_chk{idx:04d}.png", dpi=160)
    return fig, rows


def _cached_frames(scene: str, n_bins: int):
    files = sorted(CACHE_DIR.glob(f"2d_{scene}_chk*_bins{n_bins}.npz"))
    return [bands.load_frame_cache(p) for p in files]


def _scene_band_matrix(frames, key: str, source: str) -> np.ndarray:
    out = []
    for f in frames:
        row = []
        for b in f["bands"]:
            v = b["metrics"].get(key) if source == "metrics" else b["region"].get(key, np.nan)
            row.append(float(v) if v is not None else np.nan)
        out.append(row)
    return np.asarray(out, dtype=float).T  # (4 bands, n frames)


def _scene_summary(frames, key: str, source: str):
    t = np.array([f["time_s"] * 1e9 for f in frames])
    mat = _scene_band_matrix(frames, key, source)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return t, np.nanmean(mat, axis=0), np.nanstd(mat, axis=0)


def _plot_band_lines(ax, frames, key: str, source: str, scene: str) -> None:
    """每个带一条曲线；NaN 处自动断开，不跨无定义时段连线。"""
    t = np.array([f["time_s"] * 1e9 for f in frames])
    for i, band_x in enumerate(defs.BANDS_UM):
        vals = []
        for f in frames:
            if source == "metrics":
                v = f["bands"][i]["metrics"].get(key, np.nan)
            else:
                v = f["bands"][i]["region"].get(key, np.nan)
            vals.append(float(v) if v is not None else np.nan)
        ax.plot(t, np.asarray(vals, dtype=float), color=SCENE_COLORS[scene],
                ls=BAND_STYLES[i], lw=1.0, alpha=0.85,
                label=scene.replace("SandwichTxN_", "") if i == 0 else None)


def _figure_legend(fig):
    handles = [Line2D([0], [0], color="black", ls="--", lw=1.6, label="1D centerline")]
    handles += [Line2D([0], [0], color=SCENE_COLORS[s], lw=1.4,
                       label=s.replace("SandwichTxN_", "")) for s in SCENES]
    handles += [Line2D([0], [0], color="0.35", ls=ls, lw=1.0,
                       label=f"{int(bx)} µm") for bx, ls in zip(defs.BANDS_UM, BAND_STYLES)]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.015),
               ncol=5, fontsize=7, frameon=False)


def four_scene_region_summary(n_bins: int = defs.N_BINS, one_d_limit: int = 0):
    """四场景×四带的 Si 区逐格后平均量：每场景 4 条带曲线（颜色=场景，线型=带）。"""
    one = metrics.load_1d_series(one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    fields = [
        ("tele_eV", "tele_eV", "Si <Te> [eV]"),
        ("nele", "nele", "Si <ne> [cm^-3]"),
        ("dens_targ", "dens_targ", "Si <rho·targ> [g/cm3]"),
        ("Gamma_i", "gamma", "Si <Gamma_i> [1]"),
        ("Theta_e", "theta", "Si <Theta_e> [1]"),
        ("si_size_l1090_um_yt1024", "si_size_l1090_um", "Si size L10-90 (yt1024) [µm]"),
        ("sigma_si_ugcm2", "sigma_si_ugcm2", "σ_Si  [µg/cm²]"),
    ]
    fig, axes = plt.subplots(2, 4, figsize=(20, 8))
    for ax, (key, one_key, label) in zip(axes.flat, fields):
        ax.plot(t1, np.asarray(one[one_key], dtype=float), "k--", lw=1.6)
        for scene in SCENES:
            frames = _cached_frames(scene, n_bins)
            source = "metrics" if key in ("si_size_l1090_um_yt1024", "sigma_si_ugcm2") else "region"
            field_key = key if source == "metrics" else key + "_vol"
            _plot_band_lines(ax, frames, field_key, source, scene)
        ax.set_ylabel(label)
        ax.set_xlabel("time [ns]")
        ax.set_xlim(0, 1.6)
        ax.grid(alpha=0.25)
    for ax in axes.flat[len(fields):]:
        ax.axis("off")
    _figure_legend(fig)
    fig.suptitle("Four 2D scenes: 4 band curves each vs 1D baseline (all from raw chk)", y=0.98)
    fig.subplots_adjust(top=0.90, bottom=0.17)
    fig.savefig(FIGURE_DIR / "four_scenes_region_summary.png", dpi=160)
    return fig


def interface_motion(n_bins: int = defs.N_BINS, one_d_limit: int = 0):
    """界面运动：每场景 4 条带曲线；NaN 段自然留空，不跨无定义时段连线。"""
    one = metrics.load_1d_series(one_d_limit)
    fin = metrics.finalize_1d_shock(one, limit=one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    panels = [
        ("xc_left_um", "x_c left [µm]"),
        ("xa_left_um", "x_a left [µm]"),
        ("si_left_um", "Si left edge [µm]"),
        ("si_right_um", "Si right edge [µm]"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(14, 8))
    for ax, (key, label) in zip(axes.flat, panels):
        ref = fin[key] if key in fin else np.asarray(one[key], dtype=float)
        ax.plot(t1, ref, "k--", lw=1.6)
        for scene in SCENES:
            _plot_band_lines(ax, _cached_frames(scene, n_bins), key, "metrics", scene)
        ax.set_ylabel(label)
        ax.set_xlabel("time [ns]")
        ax.set_xlim(0, 1.6)
        ax.grid(alpha=0.25)
    _figure_legend(fig)
    fig.suptitle("Interface motion: 4 band curves per 2D scene vs 1D centerline", y=0.98)
    fig.subplots_adjust(top=0.90, bottom=0.17)
    fig.savefig(FIGURE_DIR / "interface_motion_four_scenes.png", dpi=160)
    return fig


def interface_validity_table(n_bins: int = defs.N_BINS, one_d_limit: int = 0):
    """输出每条界面曲线的有效帧数与最后有效时刻，核查“提前截止”。"""
    one = metrics.load_1d_series(one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    rows = []
    for key in ("xc_left_um", "xa_left_um", "si_left_um", "si_right_um"):
        v = np.asarray(one[key], dtype=float)
        rows.append({"scene": "1D", "band_x_um": "", "metric": key,
                     "n_finite": int(np.isfinite(v).sum()),
                     "last_finite_ns": float(t1[np.isfinite(v)][-1]) if np.isfinite(v).any() else float("nan"),
                     "total_frames": len(t1)})
    for scene in SCENES:
        frames = _cached_frames(scene, n_bins)
        t = np.array([f["time_s"] * 1e9 for f in frames])
        for i, band_x in enumerate(defs.BANDS_UM):
            for key in ("xc_left_um", "xa_left_um", "si_left_um", "si_right_um"):
                v = np.array([f["bands"][i]["metrics"][key] for f in frames])
                rows.append({"scene": scene, "band_x_um": band_x, "metric": key,
                             "n_finite": int(np.isfinite(v).sum()),
                             "last_finite_ns": float(t[np.isfinite(v)][-1]) if np.isfinite(v).any() else float("nan"),
                             "total_frames": len(t)})
    out = FIGURE_DIR.parent / "tables" / "interface_validity.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


def areal_density_summary(n_bins: int = defs.N_BINS, one_d_limit: int = 0):
    """σ_Si = 直接积分 ρ_Si：每场景 4 条带曲线，无阴影。"""
    one = metrics.load_1d_series(one_d_limit)
    t1 = np.asarray(one["time_ns"], dtype=float)
    sigma1 = np.asarray(one["sigma_si_ugcm2"], dtype=float)
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(t1, sigma1, "k--", lw=1.8)
    for scene in SCENES:
        frames = _cached_frames(scene, n_bins)
        t = np.array([f["time_s"] * 1e9 for f in frames])
        for i, band_x in enumerate(defs.BANDS_UM):
            vals = np.array([f["bands"][i]["metrics"]["sigma_si_ugcm2"] for f in frames], dtype=float)
            ax.plot(t, vals, color=SCENE_COLORS[scene], ls=BAND_STYLES[i],
                    lw=1.0, alpha=0.85)
    ax.set_xlabel("time [ns]")
    ax.set_xlim(0, 1.6)
    ax.set_ylabel(r"$\sigma_{\rm Si}$  [µg/cm²]")
    ax.set_title("Si areal density: direct integral of rho_Si, 4 bands per scene vs 1D")
    ax.grid(alpha=0.25)
    _figure_legend(fig)
    fig.subplots_adjust(top=0.90, bottom=0.18)
    fig.savefig(FIGURE_DIR / "areal_density_four_scenes.png", dpi=160)
    return fig
