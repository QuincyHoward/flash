"""PNG 序列直接编码 32 秒 MP4（imageio-ffmpeg 自带二进制，不依赖系统 PATH）。"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from . import config
from .paths import ensure_dirs, out_root, video_path


def frame_files(scene: str, field: str, output_root: str | Path | None = None) -> list[Path]:
    folder = out_root(output_root) / "frames" / scene / field
    if not folder.is_dir():
        return []
    return sorted(folder.glob("chk*.png"), key=lambda p: int(p.stem[3:]))


def _writer(out: Path, size: tuple[int, int], fps: float):
    import imageio_ffmpeg

    try:
        writer = imageio_ffmpeg.write_frames(
            str(out), size=size, fps=fps, codec="libx264", macro_block_size=1,
            quality=5, output_params=["-movflags", "+faststart"],
        )
    except Exception:
        writer = imageio_ffmpeg.write_frames(str(out), size=size, fps=fps, macro_block_size=1)
    writer.send(None)
    return writer


def _encode_one(job: tuple[str, str, float, bool, str | Path | None]) -> dict[str, Any]:
    scene, field, duration, refresh, output_root = job
    files = frame_files(scene, field, output_root)
    out = video_path(scene, field, output_root)
    base = {"scene": scene, "field": field, "video": out.name, "frames": len(files),
            "fps": round(len(files) / duration, 6) if files else 0.0}
    if not files:
        return {**base, "status": "error", "error": "no PNG frames"}
    if out.is_file() and not refresh:
        return {**base, "status": "skipped", "error": ""}
    try:
        with Image.open(files[0]) as im:
            width, height = im.size
        writer = None
        try:
            writer = _writer(out, (width, height), len(files) / duration)
            for png in files:
                with Image.open(png) as im:
                    frame = np.asarray(im.convert("RGB"))
                if frame.shape != (height, width, 3):
                    raise ValueError(f"PNG 尺寸不一致: {png.name} {frame.shape}")
                writer.send(frame)
        finally:
            if writer is not None:
                writer.close()
        import imageio_ffmpeg

        n_frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(out))
        return {**base, "status": "ok", "error": "",
                "encoded_frames": n_frames, "seconds": round(seconds, 3)}
    except ImportError:
        return {**base, "status": "error",
                "error": "缺少 imageio-ffmpeg；请 pip install imageio-ffmpeg"}
    except Exception as exc:
        return {**base, "status": "error", "error": f"{type(exc).__name__}: {exc}"[:500]}


def encode_all(*, workers: int = 2, duration: float = config.VIDEO_DURATION_S,
               refresh: bool = False, scenes: tuple[str, ...] | None = None,
               output_root: str | Path | None = None) -> list[dict[str, Any]]:
    ensure_dirs(output_root)
    jobs = [(scene, field, duration, refresh, output_root)
            for scene in (scenes or config.SCENES) for field in config.FIELDS]
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for job in jobs:
            rows.append(_encode_one(job))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_encode_one, job) for job in jobs]
            for future in as_completed(futures):
                rows.append(future.result())
    rows.sort(key=lambda r: (r["scene"], config.FIELDS.index(r["field"])))
    for row in rows:
        print(f"[video] {row['scene']} {row['field']}: {row['status']} "
              f"frames={row['frames']} fps={row['fps']} {row['error']}")
    return rows
