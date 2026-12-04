"""单次作业探针：sacct 状态 + 远端 chk 计数 + 作业日志尾部。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
for _cand in (HERE, *HERE.parents):
    if (_cand / "pyproject.toml").is_file():
        REPO = _cand
        break
else:
    raise RuntimeError("无法定位仓库根")
sys.path.insert(0, str(REPO))

from flash.flash_run.env.devices import credential_name  # noqa: E402
from flash.flash_run.remote.session import RemoteSession  # noqa: E402
from flash.scenarios.core.hpc.submit_cli import _remote_capture, remote_root  # noqa: E402

SCENE = "SandwichTxN_cylindrical2d"
REFINED = REPO / "flash" / "scenarios" / "private" / "Sandwich" / "TxN" / "diag_cylindrical2d" / "refined_grid"


def _remote_paths(run_id: str) -> tuple[str, str]:
    home = _remote_capture('printf "%s" "$HOME"', timeout=60)
    if not home.startswith("/"):
        raise RuntimeError(f"无法解析远端 HOME: {home!r}")
    shared = remote_root().replace("$HOME", home)
    return (f"{shared}/flash_output/{SCENE}/{run_id}",
            f"{shared}/flash_logs/{SCENE}/{run_id}")


def probe(run_id: str, job_id: str, out_dir: Path) -> dict:
    output_dir, log_dir = _remote_paths(run_id)
    out_file = f"{log_dir}/flash_{SCENE}_{job_id}.out"
    with RemoteSession(credential_name(), verbose=False) as sess:
        sacct, _err, _rc = sess.run(
            f"sacct -j {job_id} --format=JobID,State,Elapsed,ExitCode --noheader -P", timeout=120)
        count, _err, _rc = sess.run(
            f"ls -1d {output_dir}/lasslab_hdf5_chk_* 2>/dev/null | wc -l", timeout=120)
        tail, _err, _rc = sess.run(f"tail -n 15 {out_file} 2>/dev/null", timeout=120)
        alerts, _err, _rc = sess.run(
            'grep -iE "abort|error|maxblocks|block.*(full|exceed)" '
            f'{out_file} 2>/dev/null | tail -n 10', timeout=120)
    state = ""
    for line in (sacct or "").splitlines():
        parts = line.split("|")
        if len(parts) > 1 and parts[1].strip():
            state = parts[1].strip()
            break
    result = {
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id, "job_id": job_id, "state": state,
        "chk_count": int((count or "0").strip().splitlines()[-1] or 0),
        "output_dir": output_dir, "log_dir": log_dir,
        "sacct": (sacct or "").strip(), "log_tail": (tail or "").strip(),
        "alerts": (alerts or "").strip(),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "probe_status.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with (out_dir / "probe.log").open("a", encoding="utf-8") as fh:
        fh.write(f"{result['checked_utc']} state={state or 'UNKNOWN'} "
                 f"chk={result['chk_count']}\n")
    print(f"[probe] state={state or 'UNKNOWN'} chk={result['chk_count']}")
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="950010")
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--out-dir", default=str(REFINED / "runs" / "950010" / "job"))
    args = ap.parse_args()
    probe(args.run_id, args.job_id, Path(args.out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
