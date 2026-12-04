#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键刷新 FLASH-Expert 本地镜像并更新 flash-knowledge 锚点。

默认从公开远端浅克隆最新版到 staging，成功后替换本地镜像：
    <repo>/skills/flash-knowledge/upstream/FLASH-Expert/

镜像目录已在 .gitignore 中排除，不随本仓 git 分发；克隆后删除嵌套 .git。
不复用本仓 Gitee 凭据，不写入 token；远端可通过 FLASH_EXPERT_REMOTE 覆盖。

用法：
    python pull_flash_expert.py                # 拉取远端最新版并刷新镜像
    python pull_flash_expert.py --from-local   # 保留本地镜像，只更新 manifest/锚点
    python pull_flash_expert.py --status       # 查看远端 HEAD 与本地 manifest commit
    python pull_flash_expert.py --dry-run      # 仅展示计划，不落盘
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_REMOTE = "https://github.com/boxu-pku/FLASH-Expert.git"
SKILL_REL = Path("skills/flash-knowledge/SKILL.md")
UPSTREAM_REL = Path("skills/flash-knowledge/upstream/FLASH-Expert")
STAGE_REL = Path("temp/FLASH-Expert-stage")
SYNC_SCRIPT_REL = Path("scripts/sync_workbuddy_skills.py")
EXCLUDED_NAMES = {".git", ".gitmodules", ".DS_Store", "__pycache__"}
GIT_NO_PROMPT = ["git", "-c", "credential.helper=", "-c", "core.askPass="]


def info(msg: str) -> None:
    print(f"[i] {msg}")


def ok(msg: str) -> None:
    print(f"[OK] {msg}")


def warn(msg: str) -> None:
    print(f"[!] {msg}")


def fail(msg: str) -> None:
    print(f"[X] {msg}", file=sys.stderr)


def locate_root() -> Path:
    cur = Path(__file__).resolve().parent
    for _ in range(12):
        if (cur / "pyproject.toml").exists():
            return cur
        cur = cur.parent
    raise RuntimeError("Cannot locate flash package root (no pyproject.toml found)")


def run_git(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = GIT_NO_PROMPT + args
    result = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Git failed: {' '.join(cmd)}\n{(result.stderr or '').strip()}"
        )
    return result


def clean_tree(path: Path) -> None:
    for root, dirs, files in os.walk(path, topdown=False):
        root_path = Path(root)
        for d in list(dirs):
            if d in EXCLUDED_NAMES:
                target = root_path / d
                if target.is_dir():
                    shutil.rmtree(target, ignore_errors=True)
        for f in files:
            if f == ".DS_Store" or f.endswith(".pyc"):
                (root_path / f).unlink(missing_ok=True)


def count_files(path: Path) -> int:
    return sum(1 for p in path.rglob("*") if p.is_file())


def git_meta(path: Path) -> tuple[str, str]:
    sha = run_git(["-C", str(path), "rev-parse", "HEAD"]).stdout.strip()
    date = run_git(["-C", str(path), "log", "-1", "--format=%cI"]).stdout.strip()
    return sha, date


def read_manifest_meta(target: Path) -> tuple[str, str]:
    manifest = target / "UPSTREAM_MANIFEST.md"
    if not manifest.exists():
        return "", ""
    text = manifest.read_text(encoding="utf-8", errors="replace")
    sha_m = re.search(r"上游 commit：`([0-9a-f]+)`", text)
    date_m = re.search(r"上游提交时间：(\S+)", text)
    return (sha_m.group(1) if sha_m else "", date_m.group(1) if date_m else "")


def remote_head(remote: str, branch: str) -> str:
    result = run_git(
        ["ls-remote", "--heads", remote, f"refs/heads/{branch}"], check=False
    )
    if result.returncode != 0:
        return ""
    line = result.stdout.strip().splitlines()
    return line[0].split()[0] if line else ""


def replace_target(stage: Path, target: Path) -> None:
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    previous = parent / "FLASH-Expert.previous"
    if previous.exists():
        shutil.rmtree(previous, ignore_errors=True)
    moved_old = False
    if target.exists():
        target.rename(previous)
        moved_old = True
    try:
        stage.rename(target)
    except Exception:
        if moved_old and previous.exists():
            previous.rename(target)
        raise
    if moved_old and previous.exists():
        shutil.rmtree(previous, ignore_errors=True)


def write_manifest(target: Path, remote: str, sha: str, date: str, files: int) -> None:
    short = sha[:7] if sha else "unknown"
    content = f"""# FLASH-Expert 上游镜像清单

- 上游项目：FLASH-Expert
- 来源：<{remote}>
- 同步方式：从远端浅克隆工作树（`.git` 已删除），本地按需镜像，不随本仓 git 分发
- 上游 commit：`{sha}`（`{short}`）
- 上游提交时间：{date or 'unknown'}
- 同步日期：{dt.date.today().isoformat()}
- 文件数：{files}（不含 `.git`；排除 `.gitmodules`、`__pycache__`、`*.pyc`、`.DS_Store`）
- 内容：上游 README / AGENTS / CLAUDE / agent / skills（18 个 skill）/ install.sh / flash_env.sh / lint.sh
- 更新脚本：`scripts/03_git_publish/pull_flash_expert.py`（双击入口 `pull_flash_expert.bat`）

## 来源与许可

本目录是第三方项目 FLASH-Expert 的本地镜像，版权归原作者所有。上游 README 标注“仅供学术研究使用”；FLASH 4.8 本身遵循 [FLASH Code License](https://flash.uchicago.edu/site/license/)。

使用本镜像或基于其内容的 skill 回答时，保留作者与仓库出处；发表成果时建议同时致谢 FLASH-Expert 作者。

## 目录性质

- 该目录由脚本生成/刷新，视为上游只读参考；本仓自定义说明写在 `skills/flash-knowledge/SKILL.md` 与 `skills/flash-knowledge/references/`。
- 该目录已在仓库 `.gitignore` 中排除，不会随 git 分发；其他环境需运行更新脚本按需拉取。
"""
    (target / "UPSTREAM_MANIFEST.md").write_text(content, encoding="utf-8")


def update_skill_anchor(root: Path, sha: str, dry_run: bool) -> None:
    skill_md = root / SKILL_REL
    if not skill_md.exists():
        warn(f"SKILL.md missing: {skill_md}")
        return
    if not sha:
        warn("commit unknown; keep existing upstream anchor")
        return
    short = sha[:7]
    pattern = re.compile(r"^> 上游：FLASH-Expert @ .*$", re.M)
    replacement = (
        f"> 上游：FLASH-Expert @ {short}"
        "（github.com/boxu-pku/FLASH-Expert，本地可选镜像，未随 git 分发）"
    )
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    new_text, n = pattern.subn(replacement, text, count=1)
    if n == 0:
        warn("upstream anchor line not found; add it manually")
        return
    if dry_run:
        info(f"[dry-run] update anchor → {replacement}")
        return
    skill_md.write_text(new_text, encoding="utf-8", newline="\n")


def run_workbuddy_sync(root: Path, dry_run: bool) -> None:
    script = root / SYNC_SCRIPT_REL
    if not script.exists():
        warn(f"sync script missing: {script}")
        return
    if dry_run:
        info(f"[dry-run] run {script} --check")
        return
    result = subprocess.run(
        [sys.executable, str(script)], cwd=root,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        warn(f"WorkBuddy sync failed:\n{(result.stderr or result.stdout).strip()}")
    else:
        ok("WorkBuddy skills synced")


def status_mode(root: Path, remote: str, branch: str, target: Path) -> int:
    local_sha, local_date = read_manifest_meta(target)
    head = remote_head(remote, branch)
    print(f"[i] remote : {remote} ({branch})")
    print(f"[i] HEAD   : {head or 'unavailable'}")
    print(f"[i] local  : {local_sha or 'unknown'} ({local_date or 'unknown'})")
    if head and local_sha:
        if head == local_sha:
            ok("local mirror matches remote HEAD")
        else:
            warn("local mirror differs from remote HEAD; run without --status to refresh")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--remote", default=os.environ.get("FLASH_EXPERT_REMOTE", DEFAULT_REMOTE))
    ap.add_argument("--branch", default="main")
    ap.add_argument("--from-local", action="store_true", help="keep local mirror; only refresh manifest/anchor")
    ap.add_argument("--commit", default="", help="commit to record with --from-local when manifest is absent")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    root = locate_root()
    target = root / UPSTREAM_REL
    stage = root / STAGE_REL
    remote = args.remote

    if args.status:
        return status_mode(root, remote, args.branch, target)

    if args.from_local:
        if not target.is_dir():
            fail(f"local mirror missing: {target}")
            return 1
        sha, date = read_manifest_meta(target)
        if args.commit:
            sha = args.commit
        files = count_files(target) - (1 if (target / "UPSTREAM_MANIFEST.md").exists() else 0)
        info(f"from-local: keep {target}")
        if args.dry_run:
            info(f"[dry-run] write manifest ({files} files, commit {sha[:7] if sha else 'unknown'})")
            update_skill_anchor(root, sha, True)
            run_workbuddy_sync(root, True)
            ok("dry-run complete")
            return 0
        write_manifest(target, remote, sha, date, files)
        update_skill_anchor(root, sha, False)
        run_workbuddy_sync(root, False)
        ok("local manifest/anchor updated")
        return 0

    # default: remote shallow clone → staged replace
    if args.dry_run:
        head = remote_head(remote, args.branch)
        info(f"[dry-run] clone --depth 1 {remote} ({args.branch})")
        info(f"[dry-run] remote HEAD: {head or 'unavailable'}")
        info(f"[dry-run] replace mirror: {target}")
        info("[dry-run] write UPSTREAM_MANIFEST.md and update SKILL.md anchor")
        run_workbuddy_sync(root, True)
        ok("dry-run complete")
        return 0

    if stage.exists():
        shutil.rmtree(stage, ignore_errors=True)
    stage.parent.mkdir(parents=True, exist_ok=True)
    info(f"shallow clone from {remote} ({args.branch})")
    try:
        run_git([
            "clone", "--depth", "1", "--single-branch", "--branch", args.branch,
            remote, str(stage),
        ])
    except Exception as exc:
        fail(str(exc))
        fail("remote clone failed; existing mirror left untouched")
        return 1
    sha, date = git_meta(stage)
    clean_tree(stage)
    files = count_files(stage)
    try:
        replace_target(stage, target)
    except Exception as exc:
        fail(f"mirror replace failed: {exc}")
        return 1
    write_manifest(target, remote, sha, date, files)
    update_skill_anchor(root, sha, False)
    run_workbuddy_sync(root, False)
    ok(f"FLASH-Expert mirror updated: {sha[:7]} ({files} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
