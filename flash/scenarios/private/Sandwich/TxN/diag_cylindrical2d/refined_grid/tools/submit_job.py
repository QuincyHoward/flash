"""上传 refined 输入并提交 slurm 作业（绕过 local_upload 的本地重新生成）。"""
from __future__ import annotations

import argparse
import json
import sys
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
from flash.flash_run.remote.executors import SSHExecutor  # noqa: E402
from flash.flash_run.remote.job_submit import render_job, submit_job  # noqa: E402
from flash.flash_run.remote.session import RemoteSession  # noqa: E402
from flash.scenarios.core.hpc.hpc_job import get_scene_hpc_job  # noqa: E402
from flash.scenarios.core.hpc.submit_cli import (  # noqa: E402
    _remote_capture, build_request, remote_root,
)

SCENE = "SandwichTxN_cylindrical2d"
RUN_ID = "950011"
REFINED = REPO / "flash" / "scenarios" / "private" / "Sandwich" / "TxN" / "diag_cylindrical2d" / "refined_grid"


def _home() -> str:
    home = _remote_capture('printf "%s" "$HOME"', timeout=60)
    if not home.startswith("/"):
        raise RuntimeError(f"无法解析远端 HOME: {home!r}")
    return home


def _paths(run_id: str) -> tuple[str, str, str, str, str]:
    decl = get_scene_hpc_job(SCENE)
    home = _home()
    shared = remote_root().replace("$HOME", home)
    flash_home = decl.flash_home_default.replace("$HOME", home)
    source_dir = f"{shared}/{decl.input_rel_dir}"
    output_dir = f"{shared}/flash_output/{SCENE}/{run_id}"
    log_dir = f"{shared}/flash_logs/{SCENE}/{run_id}"
    return shared, flash_home, source_dir, output_dir, log_dir


def upload_inputs(local_dir: Path, source_dir: str) -> int:
    with RemoteSession(credential_name(), verbose=False) as sess:
        sess.run(f"mkdir -p {source_dir}", timeout=60)
        n = 0
        for item in sorted(local_dir.iterdir()):
            if not item.is_file():
                continue
            if not sess.upload(str(item), f"{source_dir}/{item.name}"):
                raise RuntimeError(f"输入上传失败: {item.name}")
            n += 1
    print(f"[submit] uploaded {n} files -> {source_dir}")
    return n


def submit(run_id: str = RUN_ID, dry_run: bool = False,
           nodes: int | None = None, ntasks: int | None = None) -> dict:
    decl = get_scene_hpc_job(SCENE)
    shared, flash_home, source_dir, output_dir, log_dir = _paths(run_id)
    local_input = REFINED / "inputs" / run_id / "sim_input_si"
    if not local_input.is_dir():
        raise FileNotFoundError(f"refined 输入不存在: {local_input}")
    job_dir = REFINED / "runs" / run_id / "job"
    job_dir.mkdir(parents=True, exist_ok=True)

    if dry_run:
        print(f"[submit] DRY-RUN source={source_dir} output={output_dir} log={log_dir}")
    else:
        upload_inputs(local_input, source_dir)

    use_nodes = nodes or decl.nodes
    use_ntasks = ntasks or decl.ntasks
    req = build_request(
        SCENE, run_id, use_ntasks, use_nodes, 1,
        decl.time_limit or "", "", "", "", flash_home, shared, "", "", decl.launcher)
    rendered = render_job(req)
    (job_dir / "sbatch_preview.sh").write_text(rendered.script_text, encoding="utf-8")
    meta = {
        "scene": SCENE, "run_id": run_id, "dry_run": dry_run,
        "ntasks": use_ntasks, "nodes": use_nodes, "launcher": decl.launcher,
        "source_dir": source_dir, "output_dir": output_dir, "log_dir": log_dir,
        "script_path": rendered.script_path, "job_name": rendered.job_name,
    }
    if dry_run:
        print(f"[submit] dry-run 脚本已保存: {job_dir / 'sbatch_preview.sh'}")
        print(f"[submit] job_name={rendered.job_name} output={output_dir} log={log_dir}")
        return meta

    res = submit_job(req, executor=SSHExecutor())
    meta.update(res)
    (job_dir / "submission.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[submit] job_id={res.get('job_id')} log_dir={res.get('log_dir')}")
    print(f"[submit] output_dir={res.get('output_dir')}")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=RUN_ID)
    ap.add_argument("--nodes", type=int, default=None)
    ap.add_argument("--ntasks", type=int, default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    submit(args.run_id, dry_run=args.dry_run, nodes=args.nodes, ntasks=args.ntasks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
