"""VTi_oldstyle exact-clone shared builder.

旧算例 runfiles 是唯一真相源。生成出的 flash.par / F90 / cn4 与旧算例逐字节一致；
只允许 ``sim_sampRadius`` 随 1/2/3 µm 变化。Config 由对应深度的 setup_params 重建；
原版 Config 未保存在旧 runfiles 中，无法做逐字节哈希核验。
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path
from typing import Dict, Iterable

HERE = Path(__file__).resolve().parent
REF = HERE / "ref"
INPUT_ROOT = HERE / "flash_input"
OUTPUT_ROOT = HERE / "flash_output"
PLOTS_ROOT = HERE / "plots"

DEFAULT_OLD_INPUT_ROOT = Path(
    r"E:/ProgramsPATH/VMware/SharedFiles/Ubuntu24/FLASHWorkspace/FLASHProjectData/data/input"
)

CASE_DIRS: Dict[int, Path] = {
    1: DEFAULT_OLD_INPUT_ROOT
    / "ReDo042sp_CH042sp1um8.00e-02"
    / "ReDo042sp_CH042sp1um8.00e-022026"
    / "hdf5files_20260331_205557"
    / "runfiles",
    2: DEFAULT_OLD_INPUT_ROOT
    / "ReDo042sp_CH042sp2um8.00e-02"
    / "ReDo042sp_CH042sp2um8.00e-022026"
    / "hdf5files_20260331_215819"
    / "runfiles",
    3: DEFAULT_OLD_INPUT_ROOT
    / "ReDo042sp_CH042sp3um8.00e-02"
    / "ReDo042sp_CH042sp3um8.00e-022026"
    / "hdf5files_20260331_231147"
    / "runfiles",
}

F90_NAMES = (
    "Simulation_data.F90",
    "Simulation_init.F90",
    "Simulation_initBlock.F90",
    "Grid_markRefineDerefine.F90",
    "Grid_markRefineSpecialized.F90",
)
CN4_NAMES = (
    "He-BADGER-TOPS-Final.cn4",
    "V-BADGER-TOPS.cn4",
    "CH-QC-1-001.cn4",
    "Ti-BADGER-TOPS.cn4",
)
SPECIES = ("cham", "samp", "shld", "targ")
SOURCE_MAKEFILE = b"Simulation += Simulation_data.o\n"

REQUESTS_BLOCK = """REQUIRES Driver
REQUIRES physics/Hydro

USESETUPVARS ThreeT

IF ThreeT
   REQUESTS physics/Diffuse/DiffuseMain/Unsplit

   REQUESTS physics/sourceTerms/Heatexchange/HeatexchangeMain/Spitzer
   REQUESTS physics/materialProperties/Conductivity/ConductivityMain/SpitzerHighZ
ENDIF

DATAFILES He-BADGER-TOPS-Final.cn4
DATAFILES V-BADGER-TOPS.cn4
DATAFILES CH-QC-1-001.cn4
DATAFILES Ti-BADGER-TOPS.cn4
"""

SETUP_FLAGS = (
    "-1d +cartesian -nxb=16 +hdf5typeio species=cham,targ,shld,samp "
    "+mtmmmt +laser +uhd3t +mgd mgd_meshgroups=10 "
    "ed_maxPulseSections=300 -maxblocks=1000"
)

_PARAM_RE = re.compile(
    r"^\s{4}([A-Za-z_]\w*)\s+\[(REAL|STRING|BOOLEAN|INTEGER)\]\s+\[(.*?)\]\s*$"
)


def log(msg: str, level: str = "INFO") -> None:
    tag = {"INFO": "[i]", "OK": "[OK]", "WARN": "[!]", "ERROR": "[X]", "STEP": "[-]"}.get(level, "[i]")
    print(f"  {tag} {msg}")


def _repo_root() -> Path:
    root = HERE
    while root != root.parent and not (root / "pyproject.toml").exists():
        root = root.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


_REPO_ROOT = _repo_root()


def old_input_root() -> Path:
    """旧输入根目录。FLASH_OLD_INPUT_ROOT 最高优先；兼容旧 FLASH_OLD_VM_WS。"""
    explicit = os.environ.get("FLASH_OLD_INPUT_ROOT", "").strip()
    if explicit:
        return Path(explicit)
    vm_ws = os.environ.get("FLASH_OLD_VM_WS", "").strip()
    if vm_ws:
        p = Path(vm_ws)
        if p.name != "FLASHProjectData":
            p = p / "FLASHProjectData" / "data" / "input"
        return p
    return DEFAULT_OLD_INPUT_ROOT


def case_dir(depth: int) -> Path:
    if depth not in CASE_DIRS:
        raise ValueError(f"depth 只能是 1/2/3，收到 {depth!r}")
    root = old_input_root()
    rel = CASE_DIRS[depth].relative_to(DEFAULT_OLD_INPUT_ROOT)
    return root / rel


def scene_name(depth: int) -> str:
    return f"VTiOld{depth}"


def input_dir(depth: int) -> Path:
    return INPUT_ROOT / scene_name(depth)


def output_dir(depth: int) -> Path:
    return OUTPUT_ROOT / scene_name(depth)


def plots_dir(depth: int) -> Path:
    return PLOTS_ROOT / f"exact_{depth}um"


def _is_sim_param(name: str) -> bool:
    if name.startswith("sim_"):
        return True
    return any(name.startswith(f"{p}_{sp}") for p in ("ms", "eos", "op") for sp in SPECIES)


def config_text(depth: int) -> str:
    """从对应深度的旧 setup_params 重建 SimulationMain Config。"""
    src = REF / f"setup_params.VTiOld{depth}"
    lines = [
        REQUESTS_BLOCK.rstrip(),
        "",
        "#",
        "# SimulationMain 私有运行参数 (源自旧 build 的 setup_params)",
        "#",
    ]
    n = 0
    for raw in src.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _PARAM_RE.match(raw)
        if not m or not _is_sim_param(m.group(1)):
            continue
        name, typ, default = m.group(1), m.group(2), m.group(3).strip()
        lines.append(f"PARAMETER {name} {typ} {default}")
        n += 1
    if n < 150:
        raise RuntimeError(f"Config 参数重建过少 ({n} 个): {src}")
    return "\n".join(lines) + "\n"


def par_bytes(depth: int) -> bytes:
    """逐字节继承 2 µm 旧 par，只替换 sim_sampRadius 数值。"""
    template = (REF / "flash.par").read_bytes()
    value = f"sim_sampRadius = {depth * 1e-4:.9e}".encode("ascii")
    new, n = re.subn(rb"(?m)^sim_sampRadius[ \t]*=[ \t]*\S+", value, template, count=1)
    if n != 1:
        raise RuntimeError("sim_sampRadius 未找到，模板异常")
    expected = (case_dir(depth) / "flash.par").read_bytes()
    if new != expected:
        raise RuntimeError(f"{depth} µm par 与旧 runfiles 不一致")
    return new


def _wsl_path(path: Path) -> str:
    s = str(path)
    if s.startswith("/"):
        return s
    drive, rest = s.split(":", 1)
    return "/mnt/" + drive.lower() + rest.replace("\\", "/")


def make_run_sh(depth: int) -> str:
    name = scene_name(depth)
    objdir = f"{_sim_user_dir()}/LaserSlab_{name}"
    nprocs = _default_nprocs()
    return f"""#!/bin/bash
# exact-clone WSL run: setup -> make -> run -> collect
set -e

if [ -d /usr/local/mpich ]; then export MPI_HOME=/usr/local/mpich; fi
if [ -d /usr/local/hdf5 ]; then export HDF5_HOME=/usr/local/hdf5; export HDF5_ROOT=/usr/local/hdf5; fi
export PATH="${{MPI_HOME:+$MPI_HOME/bin:}}${{HDF5_HOME:+$HDF5_HOME/bin:}}$PATH"
export LD_LIBRARY_PATH="${{MPI_HOME:+$MPI_HOME/lib:}}${{HDF5_HOME:+$HDF5_HOME/lib:}}${{LD_LIBRARY_PATH:-}}"

FLASH_HOME="$HOME/{_sim_user_dir()}/FLASH/FLASH4.8"
OBJ_DIR="{objdir}"
PAR_FILE="flash.par"
NPROCS={nprocs}
BUILD_CORES=8
FLASH_BIN="$FLASH_HOME/$OBJ_DIR/flash4"
SETUP_CMD="./setup -auto $OBJ_DIR {SETUP_FLAGS} -objdir=$OBJ_DIR -parfile=$PAR_FILE"

SCRIPT_DIR="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
if [ -n "${{FLASH_COLLECT_DIR:-}}" ]; then
    COLLECT_DIR="$FLASH_COLLECT_DIR"
else
    COLLECT_DIR="$SCRIPT_DIR/outputfiles"
fi
mkdir -p "$COLLECT_DIR"

echo "=== VTi exact clone {depth} um ==="
echo "  FLASH_HOME: $FLASH_HOME"
echo "  OBJ_DIR:    $OBJ_DIR"
echo "  PAR_FILE:   $PAR_FILE"

SIM_SRC_DIR="$FLASH_HOME/source/Simulation/SimulationMain/$OBJ_DIR"
mkdir -p "$SIM_SRC_DIR"
cp "$SCRIPT_DIR"/Config "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Makefile "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Simulation_*.F90 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Grid_*.F90 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/*.cn4 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR/$PAR_FILE" "$SIM_SRC_DIR"/ 2>/dev/null || true

cd "$FLASH_HOME"
echo "[1/4] setup + make"
if [ ! -x "$FLASH_BIN" ]; then
    eval $SETUP_CMD
    cd "$OBJ_DIR"
    make -j$BUILD_CORES
else
    echo "  existing binary found; reusing"
fi

cd "$FLASH_HOME/$OBJ_DIR"
rm -f lasslab_hdf5_chk_* lasslab_hdf5_plt_cnt_* lasslab_forced_hdf5_plt_cnt_* \\
      lasslab*.log lasslab*.h5 flash_run.log 2>/dev/null || true
cp "$SCRIPT_DIR/$PAR_FILE" ./ 2>/dev/null || true
cp "$SCRIPT_DIR"/*.cn4 ./ 2>/dev/null || true

echo "[2/4] run FLASH"
mpirun -np $NPROCS "$FLASH_BIN" -par_file "$PAR_FILE" 2>&1 | tee flash_run.log
FLASH_EXIT=${{PIPESTATUS[0]}}
echo "  FLASH exit code: $FLASH_EXIT"

echo "[3/4] collect outputs"
cp *.h5 "$COLLECT_DIR"/ 2>/dev/null || true
cp *chk* "$COLLECT_DIR"/ 2>/dev/null || true
cp *plt* "$COLLECT_DIR"/ 2>/dev/null || true
cp flash_run.log "$COLLECT_DIR"/ 2>/dev/null || true

echo "[4/4] done"
echo "  outputs: $COLLECT_DIR"
exit $FLASH_EXIT
"""


def make_submit_sh(depth: int) -> str:
    """HPC 备用脚本；本轮用户选择 WSL，不提交。"""
    name = scene_name(depth)
    objdir = f"{_sim_user_dir()}/LaserSlab_{name}"
    setup = f"./setup -auto {objdir} {SETUP_FLAGS} -objdir={objdir} -parfile=flash.par"
    return f"""#!/bin/bash
#SBATCH --job-name={name}
#SBATCH -p v5_192
#SBATCH -N 1
#SBATCH --ntasks=7
#SBATCH -t UNLIMITED
#SBATCH --output={name}_out.txt
#SBATCH --error={name}_err.txt

set -e
module purge
module load mpich/3.2-gcc9.3
module load hdf5/1.8.18
source /public1/soft/oneAPI/2022.1/setvars.sh >/dev/null 2>&1 || true

FLASH_HOME="$HOME/{_sim_user_dir()}/FLASH/FLASH4.8"
OBJ_DIR="{objdir}"
SETUP_CMD="{setup}"
SCRIPT_DIR="${{SLURM_SUBMIT_DIR:-$PWD}}"
SIM_SRC_DIR="$FLASH_HOME/source/Simulation/SimulationMain/$OBJ_DIR"
mkdir -p "$SIM_SRC_DIR"
cp "$SCRIPT_DIR"/Config "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Makefile "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Simulation_*.F90 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/Grid_*.F90 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/*.cn4 "$SIM_SRC_DIR"/ 2>/dev/null || true
cp "$SCRIPT_DIR"/flash.par "$SIM_SRC_DIR"/ 2>/dev/null || true

cd "$FLASH_HOME"
if [ ! -x "$FLASH_HOME/$OBJ_DIR/flash4" ]; then
    eval $SETUP_CMD
    cd "$OBJ_DIR"
    make -j32
fi
cd "$FLASH_HOME/$OBJ_DIR"
cp "$SCRIPT_DIR"/flash.par ./ 2>/dev/null || true
cp "$SCRIPT_DIR"/*.cn4 ./ 2>/dev/null || true
mpiexec -n ${{SLURM_NTASKS:-7}} ./flash4 -par_file flash.par 2>&1 | tee flash_run.log
FLASH_EXIT=${{PIPESTATUS[0]}}
mkdir -p "$SCRIPT_DIR/outputfiles_$(date +%Y%m%d_%H%M%S)"
cp *.h5 *chk* *plt* flash_run.log "$SCRIPT_DIR"/outputfiles_*/ 2>/dev/null || true
echo "  FLASH exit code: $FLASH_EXIT"
exit $FLASH_EXIT
"""


def layers_text(depth: int) -> str:
    b1, b2, b3, b4 = 0.0, 0.1, 0.1 + depth, 0.2 + depth
    b5 = b4 + 50.0
    rows = [
        ("He (cham)", -250.0, b1, "1e-6"),
        ("V (shld)", b1, b2, "6.11"),
        ("CH (samp)", b2, b3, "1.0"),
        ("Ti (targ)", b3, b4, "4.54"),
        ("CH (samp)", b4, b5, "1.0"),
        ("He (cham)", b5, 75.0, "1e-6"),
    ]
    lines = [f"# {scene_name(depth)} exact clone of ReDo042sp_CH042sp{depth}um8.00e-02", ""]
    lines += [f"  {n:<12} x = {a:8.3f} .. {b:8.3f} um  rho = {r}" for n, a, b, r in rows]
    lines += [
        "",
        f"  sim_sampRadius = {depth * 1e-4:.9e} cm",
        "  xmin = -250 um, xmax = +75 um, nblockx = 8, nxb = 16, lrefine_max = 8",
        "  tmax = 1.6 ns, dt output rhythm unchanged",
    ]
    return "\n".join(lines) + "\n"


def generate_inputs(depth: int) -> Dict[str, Path]:
    """生成一套 exact-clone 输入，返回主要产物路径。"""
    src = case_dir(depth)
    if not src.is_dir():
        raise FileNotFoundError(f"旧参考 runfiles 不存在: {src}")
    out = input_dir(depth)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    (out / "flash.par").write_bytes(par_bytes(depth))
    for name in F90_NAMES:
        shutil.copyfile(src / name, out / name)
    for name in CN4_NAMES:
        shutil.copyfile(src / name, out / name)
    (out / "Config").write_text(config_text(depth), encoding="utf-8", newline="\n")
    (out / "Makefile").write_bytes(SOURCE_MAKEFILE)
    (out / "run_flash.sh").write_text(make_run_sh(depth), encoding="utf-8", newline="\n")
    (out / "submit_flash.sh").write_text(make_submit_sh(depth), encoding="utf-8", newline="\n")
    (out / "LAYERS.txt").write_text(layers_text(depth), encoding="utf-8", newline="\n")
    output_dir(depth).mkdir(parents=True, exist_ok=True)
    plots_dir(depth).mkdir(parents=True, exist_ok=True)
    log(f"{scene_name(depth)} 输入生成: {out}", "OK")
    return {
        "par": out / "flash.par",
        "config": out / "Config",
        "input_dir": out,
        "output_dir": output_dir(depth),
        "plots_dir": plots_dir(depth),
    }


def generate_all(depths: Iterable[int] = (1, 2, 3)) -> Dict[int, Dict[str, Path]]:
    return {d: generate_inputs(d) for d in depths}


def _sim_user_dir() -> str:
    from flash.scenarios.core.runner import get_sim_user_dir

    return get_sim_user_dir()


def _default_nprocs() -> int:
    from flash.scenarios.core.runner import default_nprocs

    return default_nprocs(1, is_hpc=False)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="VTi_oldstyle exact-clone input builder")
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=None)
    args = ap.parse_args()
    generate_all((args.depth,) if args.depth else (1, 2, 3))
