"""VTi_old 与 VTiOld exact-clone 的时间序列对照（output_pro + yt）。

只比较对块排列不敏感的量：层边界、Ti 质心、屏蔽层压强等。不做逐帧严格等价判定。

用法:
  python compare_old_new_series.py --depth 2
  python compare_old_new_series.py --depth 2 --new <输出目录>
"""
from __future__ import annotations

import argparse
from pathlib import Path

import exact_analysis as ea
import exact_builder as eb


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=2)
    ap.add_argument("--new", default=None)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    old_root = ea.old_src(args.depth)
    new_root = Path(args.new) if args.new else eb.output_dir(args.depth)
    out = eb.plots_dir(args.depth)

    old = ea.load_series(old_root, args.workers)
    new = ea.load_series(new_root, args.workers)
    if not old or not new:
        print("[X] old/new 帧不足")
        return 1

    print("\n=== 帧序列 ===")
    print(f"  old: {len(old)} 帧, t=[{old[0]['t']*1e9:.3f}, {old[-1]['t']*1e9:.3f}] ns")
    print(f"  new: {len(new)} 帧, t=[{new[0]['t']*1e9:.3f}, {new[-1]['t']*1e9:.3f}] ns")

    out.mkdir(parents=True, exist_ok=True)
    ea.write_series_csv(old, new, out / "series_old_vs_exact.csv")
    ea.plot_series(old, new, out / "scalar_history_old_vs_exact.png")
    ea.plot_profiles(old, new, out / "density_profiles_old_vs_exact.png")
    print(f"\n[OK] {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
