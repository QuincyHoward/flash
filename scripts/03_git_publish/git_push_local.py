#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 Git 提交脚本（不联网、不推送远端）
========================================

定位: flash/scripts/03_git_publish/git_push_local.py

功能:
  * 自动检测 flash 仓库内的修改（含未跟踪文件），提交到本地 Git。
  * 提交前核查**本次待提交文件**中是否有超过 1 MiB 的文件；如有，
    打印文件路径和大小，并询问是否继续提交（本地推送）。
  * 绝不执行 git push / fetch / pull，不读取任何凭据，不访问远端。

使用示例:
  python scripts/03_git_publish/git_push_local.py
  python scripts/03_git_publish/git_push_local.py -m "update local scripts"
  python scripts/03_git_publish/git_push_local.py --threshold-mb 5
  python scripts/03_git_publish/git_push_local.py -y          # 大文件确认自动通过
  python scripts/03_git_publish/git_push_local.py -n          # 只预览，不暂存/提交
  python scripts/03_git_publish/git_push_local.py --status    # 只看状态
  python scripts/03_git_publish/git_push_local.py --allow-deletes  # 允许提交删除

护栏:
  * 默认拦截删除类变更（沿用 git_push.py 的删除护栏，避免本机文件系统
    间歇性不可见导致误删）；确属有意删除时加 --allow-deletes。
  * 大文件发现后默认询问且默认回答为“否”；非交互环境未加 -y 时直接取消。
"""

from __future__ import annotations

import argparse
import stat
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")

MIB = 1024 * 1024

RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"


class GitError(RuntimeError):
    pass


def eprint(*args, **kwargs):
    print(*args, **kwargs, file=sys.stderr)


def ok(msg: str):
    eprint(f"  {GREEN}[OK]{RESET} {msg}")


def info(msg: str):
    eprint(f"  {CYAN}[*]{RESET} {msg}")


def warn(msg: str):
    eprint(f"  {YELLOW}[!]{RESET} {msg}")


def fail(msg: str):
    eprint(f"  {RED}[X]{RESET} {msg}")


def human(nbytes: int) -> str:
    value = float(nbytes)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if abs(value) < 1024.0 or unit == "GiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} GiB"


def run_git(args: list[str], cwd: Path, check: bool = True):
    """运行 git 命令；本脚本不会调用任何远端子命令。"""
    result = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
    )
    if check and result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip() or "(no output)"
        raise GitError(f"git {' '.join(args)} 失败: {err}")
    return result


def find_git_root(start: Path) -> Path:
    result = run_git(["rev-parse", "--show-toplevel"], cwd=start.resolve(), check=False)
    if result.returncode == 0 and result.stdout.strip():
        return Path(result.stdout.strip())
    raise GitError(f"当前目录不在 Git 仓库中: {start}")


def status_entries(root: Path) -> list[tuple[str, str]]:
    """返回 (XY 状态码, 路径) 列表；兼容空格/中文/换行路径与重命名。"""
    result = run_git(
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=root
    )
    parts = result.stdout.split("\0")
    entries: list[tuple[str, str]] = []
    i = 0
    while i < len(parts):
        record = parts[i]
        i += 1
        if len(record) < 4:
            continue
        xy, path = record[:2], record[3:]
        if "R" in xy or "C" in xy:
            i += 1  # 跳过重命名/复制的源路径
        entries.append((xy, path))
    return entries


def is_deleted(xy: str) -> bool:
    return "D" in xy


def large_files(root: Path, paths: list[str], threshold: int) -> list[tuple[int, str]]:
    """检查待提交文件的当前工作区大小；不跟随符号链接。"""
    found: list[tuple[int, str]] = []
    for rel in paths:
        p = root / rel
        try:
            st = p.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode) or st.st_size <= threshold:
            continue
        found.append((st.st_size, rel))
    return sorted(found, key=lambda item: (-item[0], item[1]))


def ask_yes_no(prompt: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"y", "yes", "是", "继续"}


def auto_commit_message(entries: list[tuple[str, str]]) -> str:
    counts = Counter()
    for xy, _ in entries:
        if "?" in xy or "A" in xy:
            counts["+"] += 1
        elif "M" in xy:
            counts["~"] += 1
        elif "D" in xy:
            counts["-"] += 1
        elif "R" in xy:
            counts["R"] += 1
        else:
            counts["?"] += 1
    parts = [f"{key}{value}" for key, value in counts.items()]
    names = [path for _, path in entries[:3]]
    summary = ", ".join(names)
    if len(names) < len(entries):
        summary += f" (+{len(entries) - len(names)} more)"
    stamp = time.strftime("%Y-%m-%d %H:%M")
    return f"local({','.join(parts)}): {summary} [{stamp}]"


def stage_paths(root: Path, paths: list[str]) -> None:
    """按路径精确暂存，避免把状态检查后新出现的文件一并收入。"""
    batch: list[str] = []
    budget = 0
    for path in paths:
        size = len(path) + 1
        if batch and (len(batch) >= 200 or budget + size > 16000):
            run_git(["add", "-A", "--", *batch], cwd=root)
            batch, budget = [], 0
        batch.append(path)
        budget += size
    if batch:
        run_git(["add", "-A", "--", *batch], cwd=root)


def commit(root: Path, message: str) -> str | None:
    result = run_git(["commit", "-m", message], cwd=root, check=False)
    if result.returncode != 0:
        combined = (result.stdout or "") + (result.stderr or "")
        if "nothing to commit" in combined.lower():
            info("暂存区无实际变更，跳过提交")
            return None
        raise GitError((result.stderr or result.stdout or "commit failed").strip())
    short = run_git(["rev-parse", "--short", "HEAD"], cwd=root).stdout.strip()
    return short or "(unknown)"


def show_status(root: Path) -> None:
    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=root,
                     check=False).stdout.strip() or "(detached HEAD)"
    eprint(f"\n  {BOLD}本地 Git 状态{RESET}")
    info(f"仓库: {root}")
    info(f"分支: {branch}")
    entries = status_entries(root)
    if entries:
        eprint(f"  {'─' * 48}")
        for xy, path in entries:
            eprint(f"    {xy} {path}")
        eprint(f"  {'─' * 48}")
        info(f"共 {len(entries)} 项待提交变更")
    else:
        ok("工作区干净，无待提交变更")
    info("本脚本不会执行任何远端 Git 操作")
    eprint()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="将 flash 仓库内的修改提交到本地 Git（不联网、不推送远端），"
                    "并在提交前核查超过 1 MiB 的待提交文件",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("使用示例:")[1] if "使用示例:" in __doc__ else "",
    )
    parser.add_argument("-m", "--message", default=None, help="自定义提交信息（默认自动生成）")
    parser.add_argument("-n", "--dry-run", action="store_true", help="只预览，不暂存/提交")
    parser.add_argument("-y", "--yes", action="store_true", help="发现大文件时跳过确认直接提交")
    parser.add_argument("--status", action="store_true", help="只查看状态，不提交")
    parser.add_argument("--allow-deletes", action="store_true", help="允许提交删除（默认拦截）")
    parser.add_argument("--threshold-mb", type=float, default=1.0,
                        help="大文件阈值，单位 MiB；1 MiB = 1024*1024 字节（默认 1）")
    parser.add_argument("-r", "--root", default=None, help="仓库根目录（默认自动定位 flash 仓库）")
    args = parser.parse_args()

    if args.threshold_mb <= 0:
        fail("--threshold-mb 必须大于 0")
        return 2

    try:
        root = Path(args.root).resolve() if args.root else find_git_root(Path(__file__).resolve().parent)
        if args.status:
            show_status(root)
            return 0

        entries = status_entries(root)
        if not entries:
            ok("没有未提交的变更，无需提交")
            return 0

        deletions = [path for xy, path in entries if is_deleted(xy)]
        if deletions and not args.allow_deletes:
            fail(f"检测到 {len(deletions)} 项删除，已中止提交（本机文件系统曾出现文件间歇性不可见）")
            for path in deletions[:15]:
                eprint(f"        D {path}")
            if len(deletions) > 15:
                eprint(f"        ... 另有 {len(deletions) - 15} 项")
            warn("若确属有意删除，请加 --allow-deletes 重跑；若文件仍在磁盘，用 "
                 "git checkout HEAD -- <path> 恢复索引")
            return 2

        threshold = int(args.threshold_mb * MIB)
        files = large_files(root, [path for xy, path in entries if not is_deleted(xy)], threshold)
        branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=root,
                         check=False).stdout.strip() or "(detached HEAD)"

        eprint(f"\n  {BOLD}本地 Git 提交{RESET}")
        info(f"仓库: {root}")
        info(f"分支: {branch}")
        info(f"待提交变更: {len(entries)} 项；阈值: {args.threshold_mb:g} MiB")

        if files:
            warn(f"发现 {len(files)} 个超过 {args.threshold_mb:g} MiB 的待提交文件：")
            for size, path in files:
                eprint(f"    {human(size):>12} ({size:,} B)  {path}")
            if not args.dry_run:
                if not args.yes and not ask_yes_no(
                    f"  {YELLOW}[?]{RESET} 是否继续推送（仅本地提交）？[y/N]: "
                ):
                    warn("已取消：未暂存、未提交，也未访问任何远端")
                    return 1
                if args.yes:
                    warn("--yes 已指定，跳过大文件确认")
        else:
            ok("未发现超过阈值的待提交文件")

        message = args.message or auto_commit_message(entries)
        info(f"提交信息: {message}")

        if args.dry_run:
            warn(f"[DRY-RUN] 将暂存 {len(entries)} 项变更并提交；实际未执行")
            info("本脚本不会执行 git push / fetch / pull")
            return 0

        stage_paths(root, [path for _, path in entries])
        short_sha = commit(root, message)
        if short_sha:
            ok(f"本地提交完成: {short_sha}")
        info("未执行任何远端 Git 操作（无联网、无凭据读取）")
        eprint()
        return 0
    except GitError as exc:
        fail(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
