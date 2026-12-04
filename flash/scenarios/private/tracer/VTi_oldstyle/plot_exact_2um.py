"""2 µm exact-clone 物理曲线绘图入口（output_pro + yt）。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import exact_analysis as ea


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--new", default=None, help="新算例输出目录")
    ap.add_argument("--outdir", default=None, help="图像与 CSV 输出目录")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    result = ea.make_comparison(
        2,
        Path(args.new) if args.new else None,
        Path(args.outdir) if args.outdir else None,
        args.workers,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
