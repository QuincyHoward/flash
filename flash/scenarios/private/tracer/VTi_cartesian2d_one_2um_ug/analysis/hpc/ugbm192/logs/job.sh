#!/bin/bash
#SBATCH -p v5_192
#SBATCH -N 4
#SBATCH --ntasks-per-node=48
#SBATCH --time=UNLIMITED
#SBATCH --account=nc-e
#SBATCH -J flash_VTi_cartesian2d_one_2um_ug
#SBATCH -o /publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash_logs/VTi_cartesian2d_one_2um_ug/ugbm192/flash_VTi_cartesian2d_one_2um_ug_%j.out
#SBATCH -e /publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash_logs/VTi_cartesian2d_one_2um_ug/ugbm192/flash_VTi_cartesian2d_one_2um_ug_%j.out

cd /publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192
export PYTHONUNBUFFERED=1
export FL_SHARED_ROOT="/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192"
export FL_SCRATCH_BASE="/tmp"
export FL_SCRATCH_PREFIX="flash_${SLURM_JOB_ID:-$$}"
export FL_OUTPUT_DIR="/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash_output/VTi_cartesian2d_one_2um_ug/ugbm192"
export FL_LOG_DIR="/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash_logs/VTi_cartesian2d_one_2um_ug/ugbm192"
# ── 探测节点本地快盘（scratch）──
#   判据 = 文件系统类型 tmpfs/ramfs；找不到则回退共享盘（慢但正确）
FL_SCRATCH_LOCAL=0
for cand in "${SLURM_TMPDIR:-}" "/tmp" "/var/tmp" "/dev/shm"; do
  [ -n "$cand" ] || continue
  [ -d "$cand" ] && [ -w "$cand" ] || continue
  _fstype=$(df -T "$cand" 2>/dev/null | tail -1 | awk "{print \$2}")
  case "$_fstype" in
    tmpfs|ramfs) FL_SCRATCH_BASE="$cand"; FL_SCRATCH_LOCAL=1; break;;
  esac
done
[ -n "$FL_SCRATCH_BASE" ] || FL_SCRATCH_BASE="${FL_SHARED_ROOT:-/tmp}"
export FL_SCRATCH_BASE FL_SCRATCH_LOCAL
echo "[layout] scratch base=$FL_SCRATCH_BASE local=$FL_SCRATCH_LOCAL fstype=$_fstype"
export FL_SCRATCH_ROOT="${FL_SCRATCH_BASE}/${FL_SCRATCH_PREFIX}"
export FL_BUILD_DIR="${FL_SCRATCH_ROOT}/flash_build_VTi_cartesian2d_one_2um_ug_ugbm192"
if [ "${SLURM_JOB_NUM_NODES:-1}" -gt 1 ]; then
  export FL_RUN_DIR="${FL_SHARED_ROOT}/scratch_run_${SLURM_JOB_ID:-$$}"
  echo "[layout] 多节点作业 ⇒ RUN_DIR 落共享盘 (${FL_RUN_DIR})"
else
  export FL_RUN_DIR="${FL_SCRATCH_ROOT}/flash_run_VTi_cartesian2d_one_2um_ug_ugbm192"
fi
mkdir -p "${FL_BUILD_DIR}" "${FL_RUN_DIR}"
mkdir -p "${FL_OUTPUT_DIR}" "${FL_LOG_DIR}"
# ── stage：shared → scratch ──
mkdir -p "${FL_RUN_DIR}"
find "/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash/scenarios/private/tracer/VTi_cartesian2d_one_2um_ug/sim_input" -maxdepth 1 -type f  \( -name "*.cn4" -o -name "*.par" \)  -exec cp -f {} "${FL_RUN_DIR}/" \;
echo "[layout] staged $(find "${FL_RUN_DIR}" -maxdepth 1 -type f | wc -l) files → $FL_RUN_DIR"
# ── build：编译（全部在节点本地 scratch）──
mkdir -p "/publicfs01/fs1-e/home/scfa2696/QC/FLASH/FLASH4.8/source/Simulation/SimulationMain/QC/grid_rede_ug_ugbm192"
find "/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim_bm192/flash/scenarios/private/tracer/VTi_cartesian2d_one_2um_ug/sim_input" -maxdepth 1 -type f \( -name "Config" -o -name "Makefile" -o -name "*.F90" -o -name "*.cn4" -o -name "*.par" \) -exec cp -f {} "/publicfs01/fs1-e/home/scfa2696/QC/FLASH/FLASH4.8/source/Simulation/SimulationMain/QC/grid_rede_ug_ugbm192/" \;
echo "[layout] 源文件就绪: $(find "/publicfs01/fs1-e/home/scfa2696/QC/FLASH/FLASH4.8/source/Simulation/SimulationMain/QC/grid_rede_ug_ugbm192" -maxdepth 1 -type f | wc -l) 个"
# ── make 并行度：按分配 CPU 推导（不依赖 sbatch task directive）──
FL_CPUS_PER_TASK="${SLURM_CPUS_PER_TASK:-1}"
FL_NNODES="${SLURM_NNODES:-${SLURM_JOB_NUM_NODES:-1}}"
FL_CPUS_ON_NODE="${SLURM_CPUS_ON_NODE:-0}"
if [ "$FL_CPUS_ON_NODE" -le 0 ]; then
  FL_CPUS_ON_NODE=$(sinfo -h -p "${SLURM_JOB_PARTITION:-}" -o "%c" 2>/dev/null | head -1)
  case "$FL_CPUS_ON_NODE" in ''|*[!0-9]*) FL_CPUS_ON_NODE=48;; esac
fi
FL_MAKE_JOBS=$(( FL_CPUS_ON_NODE * FL_NNODES / FL_CPUS_PER_TASK ))
[ "$FL_MAKE_JOBS" -lt 1 ] && FL_MAKE_JOBS=1
echo "[layout] make -j$FL_MAKE_JOBS (cpus/node=$FL_CPUS_ON_NODE nodes=$FL_NNODES cpus/task=$FL_CPUS_PER_TASK)"
cd "/publicfs01/fs1-e/home/scfa2696/QC/FLASH/FLASH4.8"
printf '%s\n' 'Y' | ./setup -auto QC/grid_rede_ug_ugbm192 -2d +cartesian +ug -nofbs +hdf5typeio species=cham,targ,shld,samp +mtmmmt +laser +uhd3t +mgd mgd_meshgroups=10 ed_maxBeams=1 ed_maxPulseSections=300 -parfile=vti_cartesian2d_one_2um_ug.par -objdir="${FL_BUILD_DIR}"
cd "${FL_BUILD_DIR}"
make -j"$FL_MAKE_JOBS" || { echo MAKE_FAIL; exit 3; }
[ -x "${FL_BUILD_DIR}/flash4" ] || { echo BUILD_FAIL_NO_FLASH4; exit 3; }
cp -f "${FL_BUILD_DIR}/flash4" "${FL_RUN_DIR}/"
# ── run：运行（scratch）──
# 运行期环境（禁 mpich 模块：它带 Intel 2018 MPI，会与 oneAPI
# 2022.1 编译产物版本不匹配 ⇒ MPI_Init SIGSEGV）
module purge >/dev/null 2>&1
module load hdf5/1.8.18 >/dev/null 2>&1
export LD_LIBRARY_PATH="/public1/soft/intel/2018/compilers_and_libraries_2018.2.199/linux/mpi/intel64/lib:/opt/slurm/slurm/lib:/public1/soft/hdf5/1.8.18/lib:/public1/soft/oneAPI/2022.1/compiler/2022.0.0/linux/compiler/lib/intel64_lin:/public1/soft/gcc/9.3.0-new/lib64"
export PATH="/public1/soft/intel/2018/compilers_and_libraries_2018.2.199/linux/mpi/intel64/bin:$PATH"
cp -f "${FL_BUILD_DIR}/flash.par" "${FL_RUN_DIR}/flash.par" 2>/dev/null || true
cd "${FL_RUN_DIR}"
srun -n 192 ./flash4
# ── 归档：scratch → shared（只有需要留存的产物才写共享盘）──
shopt -s nullglob
cd "${FL_RUN_DIR}"
for f in *chk* *.log; do
  [ -f "$f" ] || continue
  cp -f "$f" "${FL_OUTPUT_DIR}/" 2>/dev/null || true
done
shopt -u nullglob
echo "[layout] 归档 $(ls -1 "${FL_OUTPUT_DIR}" 2>/dev/null | wc -l) 个文件 → ${FL_OUTPUT_DIR}"
[ "$(ls -1 "${FL_OUTPUT_DIR}" 2>/dev/null | wc -l)" -gt 0 ] || { echo ARCHIVE_EMPTY_FAIL; exit 4; }
echo FLASH_JOB_DONE
