# -*- coding: utf-8 -*-
"""逐时刻、逐块能量守恒检验（instrumented chk）。

chk 变量（均 ≤4 字符）：
  eu0=初始总能密度, cto=当前总变化, cla=激光累积, cra=辐射净源累积,
  cot=源码侧残差 = cto-cla-cra（未含完整分量时为诊断）。
检验：对每个 chk、每个 block，按 cell 体积求各量块总量，
  residual = Σcto - Σcla - Σcra - Σcot 应接近 0（源码定义自洽），
  并给出 U-U0-cto 的自洽检查（应严格为 0）。
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ANALYSIS = HERE.parent
sys.path.insert(0, str(ANALYSIS))
import tracer_io  # noqa: E402

CHK_DIR = tracer_io.SCEN / "flash_output"
OUT_CSV = HERE / "data" / "block_closure.csv"
EF_VARS = ["eu0", "cto", "cla", "cra", "cot"]
VAR_NEED = ["dens", "velx", "pres", "eele", "eion", "erad"] + EF_VARS


def main() -> int:
    files = sorted(CHK_DIR.glob("lasslab_hdf5_chk_*"))
    if not files:
        print("未找到 instrumented chk")
        return 2
    rows = []
    for p in files:
        fr = tracer_io.read_frame(p, VAR_NEED)
        x = fr["x"]
        # 估算 block id：按 x 排序后每 NXB 个 cell 一块（AMR 叶块大小不同，用坐标聚类）
        # 更稳妥：用 HDF5 原始 block size 重建每 cell 的 block key。
        import h5py
        with h5py.File(p, "r") as f:
            leaf = np.asarray(f["node type"]).ravel() == 1
            coords = np.asarray(f["coordinates"])[:, 0][leaf]
            order = np.argsort(coords, kind="stable")
            bsize = np.asarray(f["block size"])[:, 0][leaf]
            nx = None
            for v in VAR_NEED:
                if v in [str(n).strip("[]b' ").strip() for n in f["unknown names"][()]]:
                    nx = np.asarray(f[v]).shape[-1]
                    break
            # per-cell block id in ORIGINAL block order, then reorder cells by x
            bkey_orig = np.concatenate([np.full(nx, i) for i in range(len(coords))])
            cell_order = np.concatenate([np.arange(i*nx, (i+1)*nx) for i in order])
            bx_orig = np.concatenate([np.full(nx, bsize[i]) for i in range(len(coords))])
            bkey = bkey_orig[cell_order]
            dx_cm = bx_orig[cell_order] / nx
        # read_frame 已按 x 排序，与 bkey 顺序一致
        t = fr["time"] * 1e9
        w = dx_cm * 1e-4 * 1e4  # cm -> um? 只用于相对量; 块总量用 dx_cm (cm)
        w_cm = dx_cm
        for bid in np.unique(bkey):
            m = bkey == bid
            def s(v):
                return float(np.nansum(np.asarray(fr[v])[m] * w_cm[m]))
            cto, cla, cra, cot = s("cto"), s("cla"), s("cra"), s("cot")
            eu0 = s("eu0")
            # cto 来自每步钩子调用点（物理步之前），比 chk 输出时刻滞后一步；
            # 后处理用 U-U0 作为该 chk 时刻的真实能量变化。
            cto_true = None  # filled after U_sum below
            # 当前总能量（3T + kinetic）块总量，除 eu0 外需重新算
            dens = fr["dens"][m]
            vel = fr["velx"][m]
            U = 0.5*dens*vel**2 + dens*(fr["eion"][m] + fr["eele"][m] + fr["erad"][m])
            U_sum = float(np.nansum(U * w_cm[m]))
            cto_true = U_sum - eu0
            resid = cto_true - cto  # hook lag diagnostic
            rows.append({
                "chk": p.name, "t_ns": t, "block": int(bid),
                "ncell": int(m.sum()), "x_min_um": float(x[m].min()),
                "x_max_um": float(x[m].max()),
                "U": U_sum, "U0": eu0, "CTO": cto, "CTO_TRUE": cto_true,
                "CLA": cla, "CRA": cra, "COT": cot,
                "resid_U_U0_CTO": resid,
                "resid_src": cto_true - cla - cra - cot,
            })
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        wcsv = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wcsv.writeheader()
        for r in rows:
            wcsv.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                           for k, v in r.items()})
    print(f"block rows {len(rows)} → {OUT_CSV}")
    # 摘要
    a = np.array([abs(r["resid_U_U0_CTO"]) for r in rows])
    b = np.array([abs(r["resid_src"]) for r in rows])
    scale = np.array([max(abs(r["U"]), abs(r["U0"]), 1e-30) for r in rows])
    print(f"selfcons max_abs={a.max():.3e} rel_max={(a/scale).max():.3e}")
    print(f"source  max_abs={b.max():.3e} rel_max={(b/scale).max():.3e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
