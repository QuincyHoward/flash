"""完整性校验：帧数、PNG、MP4、时长与尺寸一致性。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from . import config, manifest
from .paths import chk_paths, frame_path, manifest_path, validation_path, video_path


def _png_size(path: Path) -> tuple[int, int]:
    with Image.open(path) as im:
        return im.size


def verify(*, limit: int = 0, check_video: bool = True,
           duration: float = config.VIDEO_DURATION_S,
           chk_root: str | Path | None = None, scenes: tuple[str, ...] | None = None,
           output_root: str | Path | None = None) -> dict[str, Any]:
    active = scenes or config.SCENES
    mpath = manifest_path(output_root)
    rows = manifest.read_manifest(mpath) if mpath.is_file() else []
    per_scene = {scene: len(chk_paths(scene, limit, chk_root)) for scene in active}
    expected_png = sum(per_scene.values()) * len(config.FIELDS)

    ok_rows = [r for r in rows if r.get("status") == "ok"]
    errors = [r for r in rows if r.get("status") != "ok"]
    missing = []
    sizes: dict[str, set[tuple[int, int]]] = {field: set() for field in config.FIELDS}
    for scene, n_frames in per_scene.items():
        for index in range(n_frames):
            for field in config.FIELDS:
                path = frame_path(scene, field, index, output_root)
                if not path.is_file():
                    missing.append(str(path))
                else:
                    sizes[field].add(_png_size(path))

    videos: list[dict[str, Any]] = []
    if check_video:
        try:
            import imageio_ffmpeg
        except ImportError:
            videos.append({"status": "error", "error": "imageio-ffmpeg 未安装"})
        else:
            for scene in active:
                for field in config.FIELDS:
                    path = video_path(scene, field, output_root)
                    if not path.is_file():
                        videos.append({"scene": scene, "field": field, "status": "missing"})
                        continue
                    n_frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(path))
                    videos.append({"scene": scene, "field": field, "status": "ok",
                                   "frames": n_frames, "seconds": round(seconds, 3),
                                   "duration_ok": abs(seconds - duration) <= 0.5})

    result = {
        "expected_frames_per_scene": per_scene,
        "expected_png": expected_png,
        "manifest_rows": len(rows),
        "manifest_ok": len(ok_rows),
        "manifest_errors": len(errors),
        "missing_png": missing[:50],
        "png_sizes": {field: [list(s) for s in sorted(sets)] for field, sets in sizes.items()},
        "videos": videos,
        "passed": (len(rows) == expected_png and not errors and not missing
                   and all(len(sets) <= 1 for sets in sizes.values())
                   and (not check_video or bool(videos)
                        and all(v.get("status") == "ok" and v.get("duration_ok") for v in videos))),
    }
    manifest.write_json(result, validation_path(output_root))
    print(f"[verify] passed={result['passed']} png={len(ok_rows)}/{expected_png} "
          f"errors={len(errors)} missing={len(missing)} videos={len(videos)}")
    return result
