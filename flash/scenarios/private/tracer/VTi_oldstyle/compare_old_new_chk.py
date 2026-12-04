"""VTi_oldstyle 初始帧 chk_0000 对照（output_pro + yt）。

数据读取统一走 FlashDataLoader(extraction_mode="yt")，只取叶子块；
不再用裸 h5py 自行拼 AMR 块。判据避开全局剖面插值，直接统计物种质量分数 > 0.5
胞的 x 范围、密度平台与压力量级。

用法:
  python compare_old_new_chk.py --depth 2 --new <chk_0000 路径>
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict

import numpy as np

import exact_analysis as ea
import exact_builder as eb


def old_chk(depth: int) -> Path:
    return ea.old_src(depth) / "lasslab_hdf5_chk_0000"


def load_chk(path: Path) -> Dict:
    from flash.output_pro.loader import FlashDataLoader

    c = FlashDataLoader(str(path)).load(compute_derived=False, extraction_mode="yt")
    x = np.asarray(c.x, dtype=np.float64).ravel() * 1e4
    dens = np.asarray(c.data["dens"], dtype=np.float64).ravel()
    order = np.argsort(x)
    rec: Dict = {"x": x[order], "dens": dens[order], "t": float(c.simulation_time)}
    for sp in ea.SPECIES:
        if sp not in c.data:
            continue
        frac = np.asarray(c.data[sp], dtype=np.float64).ravel()[order]
        m = frac > 0.5
        if m.any():
            rec[f"{sp}_x0"] = float(rec["x"][m].min())
            rec[f"{sp}_x1"] = float(rec["x"][m].max())
            rec[f"{sp}_rho"] = float(np.median(rec["dens"][m]))
    if "shld" in rec and "pres" in c.data:
        pres = np.asarray(c.data["pres"], dtype=np.float64).ravel()[order]
        m = np.asarray(c.data["shld"], dtype=np.float64).ravel()[order] > 0.5
        if m.any():
            rec["pres_shld"] = float(np.median(pres[m]))
    return rec


def summarize(path: Path, tag: str) -> Dict:
    print(f"\n===== {tag} =====")
    print(f"  {path}")
    if not path.exists():
        print("  [X] 文件不存在")
        return {}
    rec = load_chk(path)
    x = rec["x"]
    print(f"  cells={x.size}  x range=[{x.min():.3f}, {x.max():.3f}] um")
    for sp in ea.SPECIES:
        if f"{sp}_x0" not in rec:
            continue
        print(f"  {sp:<5} x=[{rec[f'{sp}_x0']:7.3f},{rec[f'{sp}_x1']:7.3f}] um"
              f"  rho={rec[f'{sp}_rho']:.4g}")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=2)
    ap.add_argument("--new", required=True)
    ap.add_argument("--old", default=None)
    args = ap.parse_args()

    ea.require_yt()
    old = summarize(Path(args.old) if args.old else old_chk(args.depth),
                    f"VTi_old ({args.depth} um)")
    new = summarize(Path(args.new), f"VTiOld{args.depth} ({args.depth} um)")
    if not old or not new:
        return 1

    print("\n===== 差异 =====")
    for sp in ea.SPECIES:
        if f"{sp}_x0" not in old or f"{sp}_x0" not in new:
            continue
        d0 = abs(new[f"{sp}_x0"] - old[f"{sp}_x0"])
        d1 = abs(new[f"{sp}_x1"] - old[f"{sp}_x1"])
        dr = abs(new[f"{sp}_rho"] - old[f"{sp}_rho"]) / old[f"{sp}_rho"]
        print(f"  {sp:<5} 边界偏差={d0:.4f}/{d1:.4f} um, rho rel={dr:.2e}")
    if "pres_shld" in old and "pres_shld" in new:
        rel = abs(new["pres_shld"] - old["pres_shld"]) / abs(old["pres_shld"])
        print(f"  pres_shld old={old['pres_shld']:.4e} new={new['pres_shld']:.4e} rel={rel:.2e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
