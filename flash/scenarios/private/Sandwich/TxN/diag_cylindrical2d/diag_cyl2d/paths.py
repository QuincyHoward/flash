"""路径定位：复用 txn_diag 的只读 chk 定位，产物只写本诊断区。"""
from __future__ import annotations

import sys
from pathlib import Path

DIAG_ROOT = Path(__file__).resolve().parents[1]
TXN_ROOT = DIAG_ROOT.parent
DIAG_PY = TXN_ROOT / "analysis_2d" / "diag_py"
if str(DIAG_PY) not in sys.path:
    sys.path.insert(0, str(DIAG_PY))

from txn_diag import paths as txn_paths  # noqa: E402

OUTPUTS = DIAG_ROOT / "outputs"
FRAMES = OUTPUTS / "frames"
VIDEOS = OUTPUTS / "videos"
TABLES = OUTPUTS / "tables"
REPORTS = OUTPUTS / "reports"
REFINED = DIAG_ROOT / "refined_grid"


def out_root(output_root: str | Path | None = None) -> Path:
    """允许外部指定输出根；缺省仍为基线诊断区 outputs/。"""
    return Path(output_root) if output_root else OUTPUTS


def ensure_dirs(output_root: str | Path | None = None) -> None:
    root = out_root(output_root)
    for name in ("frames", "videos", "tables", "reports"):
        (root / name).mkdir(parents=True, exist_ok=True)


def chk_paths(scene: str, limit: int = 0, chk_root: str | Path | None = None) -> list[Path]:
    """外部 chk 根目录优先；否则沿用 txn_diag 的固定 baseline 定位。"""
    folder = Path(chk_root) if chk_root else txn_paths.scene_chk_dir(scene)
    return txn_paths.list_chk(folder, limit)


def frame_path(scene: str, field: str, index: int,
               output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "frames" / scene / field / f"chk{index:04d}.png"


def video_path(scene: str, field: str, output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "videos" / f"{scene}_{field}_32s.mp4"


def manifest_path(output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "tables" / "frame_manifest.csv"


def scales_path(output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "tables" / "color_scales.json"


def validation_path(output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "tables" / "validation.json"


def report_path(output_root: str | Path | None = None) -> Path:
    return out_root(output_root) / "reports" / "zoom_blob_diagnosis.md"
