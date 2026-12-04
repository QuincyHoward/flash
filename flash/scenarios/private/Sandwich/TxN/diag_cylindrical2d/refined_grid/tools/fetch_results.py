"""作业完成后的稳健 SFTP 回收：并行 + 字节校验 + .part 原子改名 + 收敛遍。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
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
CHK_RE = re.compile(r"^lasslab_hdf5_chk_\d+$")
PLT_RE = re.compile(r"^lasslab_hdf5_plt_cnt_\d+$")
LOG_RE = re.compile(r"^lasslab.*\.log$")


def _remote_dir(run_id: str) -> str:
    home = _remote_capture('printf "%s" "$HOME"', timeout=60)
    if not home.startswith("/"):
        raise RuntimeError(f"无法解析远端 HOME: {home!r}")
    shared = remote_root().replace("$HOME", home)
    return f"{shared}/flash_output/{SCENE}/{run_id}"


def _select(names: list[str], kind: str) -> list[str]:
    patterns = {"chk": CHK_RE, "plt": PLT_RE, "log": LOG_RE, "all": None}
    if kind not in patterns:
        raise ValueError(f"未知 kind: {kind}")
    pattern = patterns[kind]
    return [n for n in names if pattern is None or pattern.match(n)]


def _list_remote(rdir: str, kind: str) -> list[tuple[str, int]]:
    with RemoteSession(credential_name(), verbose=False) as sess:
        out, _err, _rc = sess.run(f"ls -1 {rdir}", timeout=120)
        names = _select([n.strip() for n in (out or "").splitlines() if n.strip()], kind)
        result = []
        for name in names:
            size_out, _err, _rc = sess.run(f"stat -c %s {rdir}/{name}", timeout=60)
            size = int((size_out or "0").strip().splitlines()[-1])
            result.append((name, size))
    return result


def _download_one(job: tuple[str, str, int, Path]) -> tuple[str, bool, str]:
    rdir, name, expect, local = job
    part = local.with_name(local.name + ".part")
    last = ""
    for attempt in range(3):
        try:
            with RemoteSession(credential_name(), verbose=False) as sess:
                if not sess.download(f"{rdir}/{name}", str(part)):
                    raise RuntimeError("SFTP download returned False")
            got = part.stat().st_size
            if got != expect:
                raise RuntimeError(f"size {got} != remote {expect}")
            os.replace(part, local)
            return (name, True, f"{got}B")
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"[:200]
            part.unlink(missing_ok=True)
    return (name, False, last)


def _run_jobs(jobs: list[tuple[str, str, int, Path]], workers: int,
              label: str) -> list[dict]:
    """并行下载 + 失败收敛遍；清单合并串行完成。"""
    rows: list[dict] = []
    if not jobs:
        return rows
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_download_one, job) for job in jobs]
        for future in as_completed(futures):
            name, ok, info = future.result()
            rows.append({"name": name, "ok": ok, "info": info})
            if not ok:
                print(f"[{label}] FAIL {name}: {info}")
    failed = [j for j in jobs if not any(r["name"] == j[1] and r["ok"] for r in rows)]
    if failed:
        print(f"[{label}] convergence pass: {len(failed)} files")
        for job in failed:
            name, ok, info = _download_one(job)
            for row in rows:
                if row["name"] == name:
                    row.update({"ok": ok, "info": info})
    return rows


def fetch(run_id: str, kind: str, out_root: Path, workers: int = 5,
          dry_run: bool = False) -> list[dict]:
    rdir = _remote_dir(run_id)
    items = _list_remote(rdir, kind)
    print(f"[fetch] {rdir}: {len(items)} files ({kind})")
    if dry_run:
        for name, size in items[:20]:
            print(f"  {name}: {size / 1e6:.1f} MB")
        return []
    target = out_root / run_id
    target.mkdir(parents=True, exist_ok=True)
    jobs = [(rdir, name, size, target / name) for name, size in items]
    rows = _run_jobs(jobs, workers, "fetch")
    with (target / f"fetch_manifest_{kind}.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["name", "ok", "info"])
        writer.writeheader()
        writer.writerows(rows)
    _write_combined_manifest(target)
    n_part = len(list(target.glob("*.part")))
    ok_count = sum(1 for r in rows if r["ok"])
    print(f"[fetch] ok={ok_count}/{len(rows)} part={n_part} -> {target}")
    return rows


def _submission(run_id: str) -> dict:
    path = REFINED / "runs" / run_id / "job" / "submission.json"
    if not path.is_file():
        raise FileNotFoundError(f"缺少提交元数据: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _list_flat_remote_files(rdir: str) -> list[tuple[str, int]]:
    """一次会话列出远端单层普通文件的名字与字节数。"""
    with RemoteSession(credential_name(), verbose=False) as sess:
        out, _err, _rc = sess.run(
            f"find {rdir} -maxdepth 1 -type f -printf '%f %s\\n'", timeout=120)
    items = []
    for line in (out or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].isdigit():
            items.append((" ".join(parts[:-1]), int(parts[-1])))
    return sorted(items)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compare_input_snapshot(run_id: str, downloaded: Path, job_dir: Path,
                            all_ok: bool) -> dict:
    """把远端实际运行的输入快照与本地生成快照逐文件比对。"""
    local_root = REFINED / "inputs" / run_id / "sim_input_si"
    result: dict = {
        "local_dir": str(local_root), "downloaded_dir": str(downloaded),
        "download_ok": all_ok,
    }
    if not all_ok:
        result.update({"ok": False, "note": "下载存在失败文件，跳过一致性核对"})
    elif not local_root.is_dir():
        result.update({"ok": False, "note": "本地快照不存在，跳过一致性核对"})
    else:
        remote_names = sorted(p.name for p in downloaded.iterdir() if p.is_file())
        local_names = sorted(p.name for p in local_root.iterdir() if p.is_file())
        common = sorted(set(remote_names) & set(local_names))
        differing = [n for n in common
                     if _sha256(downloaded / n) != _sha256(local_root / n)]
        result.update({
            "ok": not differing and remote_names == local_names,
            "remote_count": len(remote_names), "local_count": len(local_names),
            "common_count": len(common),
            "only_in_remote": sorted(set(remote_names) - set(local_names)),
            "only_in_local": sorted(set(local_names) - set(remote_names)),
            "differing_files": differing,
        })
    (job_dir / "input_compare.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[input] snapshot compare ok={result['ok']} "
          f"differing={len(result.get('differing_files', []))}")
    return result


def fetch_inputs(run_id: str, out_root: Path, workers: int = 5,
                 dry_run: bool = False) -> list[dict]:
    """并行回收远端实际运行的输入快照与提交脚本，并与本地快照核对。"""
    sub = _submission(run_id)
    source_dir = str(sub.get("source_dir", ""))
    script_path = str(sub.get("script_path", ""))
    if not source_dir.startswith("/"):
        raise RuntimeError(f"submission.json 中 source_dir 非法: {source_dir!r}")
    items = _list_flat_remote_files(source_dir)
    script_items: list[tuple[str, int]] = []
    script_rdir = ""
    if script_path.startswith("/"):
        script_rdir, _, script_name = script_path.rpartition("/")
        with RemoteSession(credential_name(), verbose=False) as sess:
            size_out, _err, _rc = sess.run(f"stat -c %s {script_path}", timeout=60)
        size = int((size_out or "0").strip().splitlines()[-1] or 0)
        script_items = [(script_name, size)]
    print(f"[input] {source_dir}: {len(items)} files; script={len(script_items)}")
    if dry_run:
        for name, size in items[:20]:
            print(f"  {name}: {size / 1e6:.3f} MB")
        return []

    snapshot = out_root / run_id / "input_snapshot"
    job_dir = out_root / run_id / "job"
    snapshot.mkdir(parents=True, exist_ok=True)
    job_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(source_dir, name, size, snapshot / name) for name, size in items]
    jobs.extend((script_rdir, name, size, job_dir / name)
                for name, size in script_items)
    rows = _run_jobs(jobs, workers, "input")
    targets = {j[1]: j[3] for j in jobs}
    for row in rows:
        row["target"] = str(targets[row["name"]].relative_to(out_root))
    with (job_dir / "input_fetch_manifest.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["name", "ok", "info", "target"])
        writer.writeheader()
        writer.writerows(rows)
    ok_count = sum(1 for r in rows if r["ok"])
    n_part = len(list(snapshot.glob("*.part"))) + len(list(job_dir.glob("*.part")))
    print(f"[input] ok={ok_count}/{len(rows)} part={n_part} -> {snapshot}")
    _compare_input_snapshot(run_id, snapshot, job_dir, ok_count == len(rows))
    return rows


def _write_combined_manifest(target: Path) -> None:
    """把各 kind 清单合并为统一视图，串行落盘。"""
    rows: list[dict] = []
    for path in sorted(target.glob("fetch_manifest_*.csv")):
        with path.open("r", newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                item = dict(row)
                item["kind"] = path.stem.removeprefix("fetch_manifest_")
                rows.append(item)
    with (target / "fetch_manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["name", "ok", "info", "kind"])
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default="950010")
    ap.add_argument("--kind", default="all", choices=["chk", "plt", "log", "all", "input"])
    ap.add_argument("--out-root", default=str(REFINED / "runs"))
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    out_root = Path(args.out_root)
    if args.kind == "input":
        fetch_inputs(args.run_id, out_root, args.workers, args.dry_run)
    else:
        fetch(args.run_id, args.kind, out_root, args.workers, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
