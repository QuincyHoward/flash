"""用 baseline chk 模拟 refined 输入，跑通对比分析链路并写自测记录。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import compare_frames

HERE = Path(__file__).resolve()
REFINED = HERE.parents[1]
TXN = REFINED.parents[1]
SCENE = "SandwichTxN_cylindrical2d"
BASELINE_CHK = TXN / "hpc_results" / SCENE / "950006"
BASELINE_OUT = REFINED.parent / "outputs"


def build_config() -> Path:
    root = REFINED / "analysis" / "950010" / "selftest"
    root.mkdir(parents=True, exist_ok=True)
    cfg = {
        "run_id": "950010",
        "scene": SCENE,
        "selftest": True,
        "baseline": {"chk_dir": str(BASELINE_CHK), "output_root": str(BASELINE_OUT),
                     "extract": False},
        "refined": {"chk_dir": str(BASELINE_CHK),
                    "output_root": str(root / "refined"), "extract": True},
        "comparison_root": str(root / "comparison"),
    }
    path = root / "config.json"
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    path = build_config()
    summary = compare_frames.run(path, workers=args.workers)
    refined_root = Path(summary["refined_chk"])
    out = REFINED / "analysis" / "950010" / "selftest" / "selftest_validation.json"
    validation = {
        "selftest": True,
        "input_chk": str(refined_root),
        "representative_chk": summary["representative_chk"],
        "metric_rows": summary["metric_rows"],
        "side_by_side_png": summary["side_by_side_png"],
        "passed": summary["metric_rows"] > 0 and summary["side_by_side_png"] > 0,
    }
    out.write_text(json.dumps(validation, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[selftest] passed={validation['passed']} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
