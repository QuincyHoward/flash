"""命令行入口：smoke / frames / videos / report / verify / all。"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from diag_cyl2d import config, extract, report, verify, video  # noqa: E402


def _default_workers() -> int:
    return min(4, os.cpu_count() or 1)


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--scene", nargs="+", default=None, help="只处理指定场景名")
    parser.add_argument("--chk-root", default=None, help="外部 chk 根目录（覆盖 baseline 定位）")
    parser.add_argument("--output-root", default=None, help="外部产物根目录")


def _overrides(args: argparse.Namespace) -> dict:
    return {
        "scenes": tuple(args.scene) if getattr(args, "scene", None) else None,
        "chk_root": getattr(args, "chk_root", None),
        "output_root": getattr(args, "output_root", None),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="cylindrical2d 亮包逐帧诊断")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_frames = sub.add_parser("frames", help="提取逐帧 PNG")
    p_frames.add_argument("--workers", type=int, default=_default_workers())
    p_frames.add_argument("--limit", type=int, default=0)
    p_frames.add_argument("--autoscale", action="store_true")
    p_frames.add_argument("--refresh", action="store_true")
    _add_common(p_frames)

    p_videos = sub.add_parser("videos", help="PNG 编码 32 秒 MP4")
    p_videos.add_argument("--workers", type=int, default=2)
    p_videos.add_argument("--refresh", action="store_true")
    _add_common(p_videos)

    p_report = sub.add_parser("report", help="生成诊断报告")
    p_report.add_argument("--title", default=None)
    p_report.add_argument("--source-note", default="")
    _add_common(p_report)

    p_verify = sub.add_parser("verify", help="完整性校验")
    p_verify.add_argument("--limit", type=int, default=0)
    p_verify.add_argument("--no-video", action="store_true")
    _add_common(p_verify)

    sub.add_parser("smoke", help="少量帧冒烟（不编码视频）")
    p_all = sub.add_parser("all", help="全流程")
    p_all.add_argument("--workers", type=int, default=_default_workers())
    p_all.add_argument("--limit", type=int, default=0)
    p_all.add_argument("--autoscale", action="store_true")
    p_all.add_argument("--refresh", action="store_true")
    _add_common(p_all)

    args = parser.parse_args(argv)
    ov = _overrides(args)

    if args.cmd == "frames":
        extract.run_frames(limit=args.limit, workers=args.workers,
                           autoscale=args.autoscale, refresh=args.refresh, **ov)
    elif args.cmd == "videos":
        video.encode_all(workers=args.workers, refresh=args.refresh,
                         scenes=ov["scenes"], output_root=ov["output_root"])
    elif args.cmd == "report":
        report.write_report(title=args.title, source_note=args.source_note, **ov)
    elif args.cmd == "verify":
        verify.verify(limit=args.limit, check_video=not args.no_video, **ov)
    elif args.cmd == "smoke":
        extract.run_frames(limit=config.SMOKE_FRAME_LIMIT, workers=1, refresh=True)
        report.write_report()
        verify.verify(limit=config.SMOKE_FRAME_LIMIT, check_video=False)
    elif args.cmd == "all":
        extract.run_frames(limit=args.limit, workers=args.workers,
                           autoscale=args.autoscale, refresh=args.refresh, **ov)
        video.encode_all(refresh=args.refresh,
                         scenes=ov["scenes"], output_root=ov["output_root"])
        report.write_report(**ov)
        verify.verify(limit=args.limit, check_video=True, **ov)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
