"""TxN 二维诊断：路径与场景清单（只读原始数据，只写 diag_py）。"""
from __future__ import annotations

import sys
from pathlib import Path

DIAG_PY = Path(__file__).resolve().parents[1]
ANALYSIS_2D = DIAG_PY.parent
TXN = ANALYSIS_2D.parent
REPO = TXN
for _ in range(8):
    if (REPO / "pyproject.toml").is_file():
        break
    REPO = REPO.parent
else:
    raise RuntimeError(f"无法定位仓库根目录: {TXN}")

ONE_D_ROOT = TXN / "SandwichTxN"
ONE_D_CHK_DIR = ONE_D_ROOT / "runs" / "000002" / "sim_output"
HPC_ROOT = TXN / "hpc_results"

SCENES = (
    "SandwichTxN_cartesian2d",
    "SandwichTxN_cartesian2d_one",
    "SandwichTxN_cylindrical2d",
    "SandwichTxN_cylindrical2d_one",
)
SCENE_RUN_IDS = {
    "SandwichTxN_cartesian2d": "950008",
    "SandwichTxN_cartesian2d_one": "950005",
    "SandwichTxN_cylindrical2d": "950006",
    "SandwichTxN_cylindrical2d_one": "950007",
}
CORE_DIR = ONE_D_ROOT / "analysis" / "InterfaceEvolution" / "core"

OUTPUTS = DIAG_PY / "outputs"
CACHE_DIR = OUTPUTS / "cache"
FIGURE_DIR = OUTPUTS / "figures"
TABLE_DIR = OUTPUTS / "tables"


def ensure_output_dirs() -> None:
    for d in (OUTPUTS, CACHE_DIR, FIGURE_DIR, TABLE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def ensure_repo_path() -> None:
    """让 flash 包与一维 core 包可被 import（不修改全局配置之外的文件）。"""
    for p in (str(REPO), str(CORE_DIR.parent)):
        if p not in sys.path:
            sys.path.insert(0, p)


def scene_chk_dir(scene: str) -> Path:
    """按 fetch_four_2d.py:27-32 的 run_id 定位二维 chk；若缺失则回退到最新 run。"""
    fixed = HPC_ROOT / scene / SCENE_RUN_IDS[scene]
    if fixed.is_dir():
        return fixed
    runs = sorted((HPC_ROOT / scene).glob("*/"), key=lambda p: p.name)
    if not runs:
        raise FileNotFoundError(f"无 chk 目录: {HPC_ROOT / scene}")
    return runs[-1]


def list_chk(folder: Path, limit: int = 0) -> list[Path]:
    files = sorted(
        folder.glob("lasslab_hdf5_chk_[0-9]*"),
        key=lambda p: int(p.name.rsplit("_", 1)[-1]),
    )
    return files[:limit] if limit > 0 else files


def chk_index(path: Path) -> int:
    return int(path.name.rsplit("_", 1)[-1])


def frame_cache_path(scene: str, index: int, n_bins: int) -> Path:
    return CACHE_DIR / f"2d_{scene}_chk{index:04d}_bins{n_bins}.npz"
