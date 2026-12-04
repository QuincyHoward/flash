"""宿主轮询：单次探针 + 固定间隔，累计约 30 分钟后正常退出。"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .probe_job import probe

SCENE = "SandwichTxN_cylindrical2d"
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL"}


def watch(run_id: str, job_id: str, out_dir: Path, minutes: float = 30.0,
          interval: float = 300.0) -> dict:
    deadline = time.monotonic() + minutes * 60.0
    last = {}
    while time.monotonic() < deadline:
        last = probe(run_id, job_id, out_dir)
        state = last.get("state", "")
        if state in TERMINAL:
            print(f"[watch] terminal state={state}，提前退出")
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(interval, remaining))
    summary = {
        "run_id": run_id, "job_id": job_id, "state": last.get("state", ""),
        "chk_count": last.get("chk_count", 0), "watched_minutes": minutes,
        "still_running": last.get("state", "") not in TERMINAL,
    }
    (out_dir / "watch_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[watch] done state={summary['state']} chk={summary['chk_count']} "
          f"still_running={summary['still_running']}")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="950010")
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--minutes", type=float, default=30.0)
    ap.add_argument("--interval", type=float, default=300.0)
    args = ap.parse_args()
    out = Path(args.out_dir) if args.out_dir else (
        Path(__file__).resolve().parents[1] / "runs" / args.run_id / "job")
    watch(args.run_id, args.job_id, out, args.minutes, args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
