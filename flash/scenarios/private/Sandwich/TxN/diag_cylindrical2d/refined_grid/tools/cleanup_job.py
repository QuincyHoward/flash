"""取消旧作业并按白名单清理远端 output/log 目录。"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
import time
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
TERMINAL = {"CANCELLED", "COMPLETED", "FAILED", "TIMEOUT", "OUT_OF_MEMORY", "NODE_FAIL", "BOOT_FAIL"}


def _shared_root() -> str:
    home = _remote_capture('printf "%s" "$HOME"', timeout=60)
    if not home.startswith("/"):
        raise RuntimeError(f"无法解析远端 HOME: {home!r}")
    shared = remote_root().replace("$HOME", home)
    if not shared.endswith("/flash_sim"):
        raise RuntimeError(f"共享根不符合预期: {shared}")
    return shared


def _safe_paths(shared: str, run_id: str) -> tuple[str, str]:
    out = f"{shared}/flash_output/{SCENE}/{run_id}"
    log = f"{shared}/flash_logs/{SCENE}/{run_id}"
    for path, kind in ((out, "flash_output"), (log, "flash_logs")):
        if not path.startswith(shared + "/") or f"/{kind}/{SCENE}/{run_id}" not in path:
            raise RuntimeError(f"白名单校验失败: {path}")
        if path.rsplit("/", 2)[-2:] != [SCENE, run_id]:
            raise RuntimeError(f"路径末段不符合预期: {path}")
    return out, log


def _state(sess: RemoteSession, job_id: str) -> str:
    out, _err, _rc = sess.run(
        f"sacct -j {job_id} --format=State --noheader -P | head -n 1", timeout=60)
    return (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""


def _terminal(state: str) -> bool:
    return bool(state) and state.split()[0] in TERMINAL


def cleanup(run_id: str, job_id: str) -> dict:
    audit: dict = {
        "run_id": run_id, "job_id": job_id,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "scene": SCENE,
    }
    shared = _shared_root()
    out_dir, log_dir = _safe_paths(shared, run_id)
    audit["shared_root"] = shared
    audit["paths"] = [out_dir, log_dir]

    with RemoteSession(credential_name(), verbose=False) as sess:
        before = _state(sess, job_id)
        audit["state_before"] = before
        if before and not _terminal(before):
            _out, err, rc = sess.run(f"scancel {shlex.quote(job_id)}", timeout=60)
            audit["scancel_rc"] = rc
            if rc != 0:
                raise RuntimeError(f"scancel 失败 rc={rc}: {(err or '')[:200]}")
        for _ in range(6):
            state = _state(sess, job_id)
            if not state or _terminal(state):
                break
            time.sleep(10)
        state = _state(sess, job_id)
        audit["state_after"] = state
        if state and not _terminal(state):
            raise RuntimeError(f"作业未进入终态: {state}")

        qout, qlog = shlex.quote(out_dir), shlex.quote(log_dir)
        _out, err, rc = sess.run(f"rm -rf -- {qout} {qlog}", timeout=180)
        audit["rm_rc"] = rc
        if rc != 0:
            raise RuntimeError(f"远端清理失败 rc={rc}: {(err or '')[:300]}")
        exists_out, _err, _rc = sess.run(f"test -e {qout} && echo YES || echo NO", timeout=60)
        exists_log, _err, _rc = sess.run(f"test -e {qlog} && echo YES || echo NO", timeout=60)
        audit["exists_after"] = {
            "output": (exists_out or "").strip().endswith("YES"),
            "log": (exists_log or "").strip().endswith("YES"),
        }
    audit["finished_utc"] = datetime.now(timezone.utc).isoformat()
    audit["ok"] = not any(audit["exists_after"].values())
    out = REFINED / "runs" / run_id / "job" / f"cleanup_{run_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[cleanup] job={job_id} state={audit['state_after'] or 'GONE'} ok={audit['ok']} -> {out}")
    return audit


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="950010")
    ap.add_argument("--job-id", default="4977770")
    args = ap.parse_args()
    cleanup(args.run_id, args.job_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
