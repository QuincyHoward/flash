from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple


@dataclass(frozen=True)
class MaterialSpec:
    name: str
    A: float
    Z: float
    rho: float
    table: str
    gamma: float = 5.0 / 3.0
    zmin: float = 1.0e-23


@dataclass(frozen=True)
class SceneSpec:
    scene_name: str
    sim_name: str
    input_subdir: str
    par_name: str
    source_input_dir: Path
    species: Tuple[str, ...]
    materials: Dict[str, MaterialSpec]
    depth_um: float
    tmax: float
    smoke_tmax: float
    checkpoint_interval_time: float
    smoke_checkpoint_interval_time: float
    checkpoint_interval_step: int = 2_000_000_000
    plot_interval_time: float = 0.0
    plot_interval_step: int = 2_000_000_000
    lrefine_level: int = 8
    nrefs: int = 2_000_000_000
    mgd_groups: int = 10
    maxblocks: int = 1000
    hpc_partition: str = "v5_192"
    hpc_ntasks: int = 48
    build_cores: int = 32
    walltime: str = "UNLIMITED"
    extra_tags: Dict[str, str] = field(default_factory=dict)
