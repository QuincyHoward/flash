# -*- coding: utf-8 -*-
"""绘制能量闭合证据图并生成 closure_report.html。"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from closure_config import DATA_DIR, FIG_DIR

HERE = Path(__file__).resolve().parent
REPORT = HERE.parent / "closure_report.html"


def read_csv(name: str) -> list[dict]:
    with (DATA_DIR / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def setup() -> None:
    plt.rcParams.update({
        "font.size": 15, "axes.titlesize": 18, "axes.labelsize": 16,
        "xtick.labelsize": 13, "ytick.labelsize": 13,
        "figure.dpi": 120, "savefig.dpi": 180,
        "font.family": "DejaVu Sans",
    })


def plot_cell_closure(rows: list[dict]) -> dict:
    t = np.array([float(r["t_ns"]) for r in rows])
    x = np.array([float(r["x_um"]) for r in rows])
    resid = np.array([float(r["residual"]) for r in rows])
    tt = np.unique(t)
    xx = np.unique(x)
    M = np.full((len(tt), len(xx)), np.nan)
    ti = {v: i for i, v in enumerate(tt)}
    xi = {v: i for i, v in enumerate(xx)}
    for a, b, c in zip(t, x, resid):
        M[ti[a], xi[b]] = c
    setup()
    fig, ax = plt.subplots(figsize=(12, 7))
    m = ax.pcolormesh(xx, tt, np.ma.masked_invalid(M), cmap="RdBu_r",
                      shading="nearest")
    ax.set_xlabel("x [um]")
    ax.set_ylabel("Time [ns]")
    ax.set_title("Best-method per-position energy residual")
    fig.colorbar(m, ax=ax, label="residual [erg/cm2/s]")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_best_residual_xt.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.hist(np.log10(np.maximum(np.abs(resid), 1e-300)), bins=80)
    ax.set_xlabel("log10 |residual|")
    ax.set_ylabel("count")
    ax.set_title("Residual distribution")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_residual_hist.png")
    plt.close(fig)
    return {
        "res_median": float(np.nanmedian(np.abs(resid))),
        "res_max": float(np.nanmax(np.abs(resid))),
    }


def plot_scores(rows: list[dict]) -> dict:
    rows = sorted(rows, key=lambda r: float(r["L2"]))[:15]
    names = [r["method"] for r in rows]
    vals = [float(r["L2"]) for r in rows]
    setup()
    fig, ax = plt.subplots(figsize=(12, 8))
    y = np.arange(len(names))
    ax.barh(y, vals, color="tab:orange")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlabel("L2 residual")
    ax.set_title("Top 15 candidate flux methods")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_method_scores.png")
    plt.close(fig)
    return {"best_method": names[0], "best_l2": vals[0]}


def plot_components(rows: list[dict]) -> None:
    comps = sorted({r["component"] for r in rows})
    setup()
    fig, ax = plt.subplots(figsize=(11, 6.5))
    for comp in comps:
        sub = [r for r in rows if r["component"] == comp]
        t = np.array([float(r["t_ns"]) for r in sub])
        res = np.array([float(r["residual"]) for r in sub])
        ax.scatter(t, res, s=8, alpha=0.4, label=comp)
    ax.set_xlabel("Time [ns]")
    ax.set_ylabel("component residual")
    ax.set_title("Electron / ion / radiation component residuals")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_component_residuals.png")
    plt.close(fig)


def write_report(summary: dict) -> None:
    best = summary["best"]
    res = summary["res"]
    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>能量方程闭合检验报告</title>
<style>
body{{background:#0e1117;color:#e6edf3;font-family:'Segoe UI','Microsoft YaHei',sans-serif;margin:0}}
header{{padding:28px 5%;border-bottom:1px solid #30363d}}
main{{padding:24px 5%}}
h1{{margin:0;font-size:28px}} h2{{color:#58a6ff;border-left:4px solid #58a6ff;padding-left:10px}}
.note{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:16px}}
.warn{{background:#2b1d0e;border:1px solid #9e6a03;color:#ffd9a8}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:16px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;overflow:hidden}}
.card h3{{margin:0;padding:10px 14px;font-size:15px;border-bottom:1px solid #30363d}}
.card img{{width:100%;display:block;background:#fff}}
code{{background:#21262d;padding:2px 5px;border-radius:4px;color:#d2a8ff}}
</style></head><body>
<header><h1>VCH_ml_de2um 逐位置能量方程闭合检验</h1>
<div style="color:#8b949e">主算例 1.6 ns chk + 插桩短测验证 · 2026-12-02</div></header>
<main>
<section><h2>结论</h2><div class="note warn">
<p>现有 1.6 ns chk 的 30 个能量相关变量均可读取，但候选公式评分的最佳组合仍无法让残差接近零：</p>
<p><code>{best['best_method']}</code>，L2=<code>{best['best_l2']:.3e}</code>，逐位置残差中位数 <code>{res['res_median']:.3e}</code>，最大 <code>{res['res_max']:.3e}</code>。</p>
<p>因此不能声称现有 chk 已复原能量方程。主要缺失：精确 Riemann 面通量、步同步累计激光源、电子导热累计、辐射扩散累计、3T 压强功与电子-离子交换。</p>
<p>已设计最小插桩方案并本地 WSL 短测成功，12 个变量名均 ≤4 字符：<code>eu0 cto chy cra crd cec cla chx cot fxm fxe fxr</code> 全部出现在 chk 中。</p>
</div></section>
<section><h2>证据图</h2><div class="grid">
<div class="card"><h3>最佳方法逐位置残差 x-t</h3><img src="energy_equation_closure/figures/fig_best_residual_xt.png"></div>
<div class="card"><h3>残差分布</h3><img src="energy_equation_closure/figures/fig_residual_hist.png"></div>
<div class="card"><h3>候选方法评分</h3><img src="energy_equation_closure/figures/fig_method_scores.png"></div>
<div class="card"><h3>3T 分量残差</h3><img src="energy_equation_closure/figures/fig_component_residuals.png"></div>
</div></section>
<section><h2>下一步</h2><div class="note">
<p>插桩短测验证了变量导出。若要严格闭合，需要在 Driver 调用 Hydro/RadTrans/Diffuse/EnergyDeposition 前后直接累计逐格能量差，或输出真实面通量；`Simulation_adjustEvolution` 钩子仍存在一步对齐误差。</p>
<p>在闭合判据成立前，不应把能流图解释成已验证的物理结论。</p>
</div></section>
</main></body></html>"""
    REPORT.write_text(html, encoding="utf-8")
    print(f"report → {REPORT}")


def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    res = plot_cell_closure(read_csv("cell_closure.csv"))
    best = plot_scores(read_csv("method_scores.csv"))
    plot_components(read_csv("component_closure.csv"))
    write_report({"res": res, "best": best})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
