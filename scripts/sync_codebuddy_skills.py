#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_codebuddy_skills — 将仓库级 skills/ 镜像到 CodeBuddy 项目级 .codebuddy/skills/。

镜像语义与 ``scripts/sync_workbuddy_skills.py`` 完全一致：
    <repo>/skills/<name>/  →  <repo>/.codebuddy/skills/<name>/

本脚本只管理 ``.codebuddy/skills/``，不触碰 ``.codebuddy/plans/`` 或其他
``.codebuddy`` 内容。实现直接复用 WorkBuddy 同步脚本的清点、比较与镜像函数，
仅替换目标根目录，避免复制逻辑产生漂移。

用法：
    python scripts/sync_codebuddy_skills.py             # 全量镜像
    python scripts/sync_codebuddy_skills.py --dry-run   # 只打印计划，不落盘
    python scripts/sync_codebuddy_skills.py --check     # 只校验一致性（CI 用）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import sync_workbuddy_skills as base  # noqa: E402

# 唯一差异：目标根目录改为 CodeBuddy 项目级 skills 目录。
base.DST = base.REPO / ".codebuddy" / "skills"


def main() -> int:
    ap = argparse.ArgumentParser(description="skills/ → .codebuddy/skills/ 镜像同步")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="只打印计划，不落盘")
    g.add_argument("--check", action="store_true", help="只校验一致性（CI 用）")
    args = ap.parse_args()

    if args.check:
        return base.check()
    return base.do_sync(dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
