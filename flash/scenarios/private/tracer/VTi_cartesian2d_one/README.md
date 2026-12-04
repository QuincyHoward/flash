# VTi_cartesian2d_one

> 最后核对：2026-12-04 · commit 5970a5c

VTiOld2（2 µm CH）的二维笛卡尔派生场景。x 为激光与层堆叠方向，y 为横向平顶光斑方向。

## 几何

- 域：`x=[-300, 75] µm`，`y=[-600, 600] µm`。
- 材料沿 x 铺叠，y 方向铺满；V/Ti 厚度都严格继承 1D 的 `0.1 µm`。

| 层 | x 范围 | 厚度 | 密度 |
|---|---:|---:|---:|
| He | `-300…0 µm` | 上游腔 | `1e-6` |
| V | `0…0.1 µm` | `0.1 µm` | `6.11` |
| CH | `0.1…2.1 µm` | `2 µm` | `1.0` |
| Ti | `2.1…2.2 µm` | `0.1 µm` | `4.54` |
| CH | `2.2…52.2 µm` | `50 µm` | `1.0` |
| He | `52.2…75 µm` | 下游腔 | `1e-6` |

层边界（cm）：`0 / 1e-5 / 2.1e-4 / 2.2e-4 / 5.22e-3`。

## 激光与功率换算

- 单束激光沿 +x 正入射；lens/target 半宽均 `500 µm`，平行平顶。
- 保留 VTiOld2 的 82 点强度曲线，逐点保持 1D `W/cm²`。
- 面积 `A=π(0.05 cm)^2=7.853981633974483e-3 cm²`。
- par 中写 3D 等效功率 `P3D(t)=I_1D(t)×A`；峰值约 `2.474e12 W`。
- `ed_adjustBeamsTargetIntensity=.true.`，FLASH 内部按 `2P3D/(πr)` 转为 2D 线强度，等效峰值 `2r·I_1D≈3.15e13 W/cm`。

## AMR 规则

`Grid_markRefineDerefine.F90` 使用物种实时判据，不绑定 Ti 初始位置：

- x：含 `shld/targ` 为一级；含 `samp` 时按到最近 `shld/targ` 的距离分级，`≤5 µm` 为二级、更远为三级；`cham` 为三级。
- y：`|y|≤300 µm` 一级、`300–500 µm` 二级、`500–600 µm` 三级。
- 组合取较低优先级；目标 `lrefine=7/5/3`。
- `dens/tele` 梯度辅助，但不能越过目标等级。
- V/Ti 只有 `0.1 µm`：`Simulation_initBlock` 用子胞重叠体积分数保证薄层在粗网格也写入；前 6 次细化调用用解析窗口 `x∈[0, 2.5e-4] cm`（0–2.5 µm，覆盖 V/CH/Ti）、`|y|<=1.0e-2 cm`（±100 µm）播种到 `lrefine=7`，避免全 y 同时最高细化导致 OOM；后续由物种场接管。
- x 方向最终采用 `nblockx=10`、`nxb=32`，基底 dx≈`1.171875 µm`，`lrefine=7` 时 dx≈`0.01831 µm`，使 0.1 µm V/Ti 在核心区由约 5.46 个单元表达（验收实测 V/Ti 均 5 格）。

## 命令

```bash
# 生成短验证输入
python vti_cartesian2d_one.py gen --force --tmax 1e-13

# 静态检查
python vti_cartesian2d_one.py validate --tmax 1e-13

# 本机短跑（可选）
python vti_cartesian2d_one.py run --tmax 1e-13 --nproc 4 --mode wsl --timeout 3600

# HPC 极短验证（实测 4 任务通过；48 任务在启动阶段异常）
python -m flash.scenarios.core.entry.cli submit VTi_cartesian2d_one --run-id 000008 --tmax 1e-13 --ntasks 4
```

HPC 墙钟设为 `UNLIMITED`；提交器产物写入 `flash_output/VTi_cartesian2d_one/<run_id>/`、日志写入 `flash_logs/VTi_cartesian2d_one/<run_id>/`，本机 `run` 子命令输出仍写外置 `flash_sim_runs/VTi_cartesian2d_one/run_*`。

## chk-only 输出策略（2026-12-02 起）

- 只保存 checkpoint，不保存 plotfile：
  - `checkpointFileIntervalTime = 1.0e-11 s`，即每 10 ps 一次；
  - `checkpointFileIntervalStep = 2.0e9`，禁用步数触发；
  - `plotFileIntervalTime = 0.0`，`plotFileIntervalStep = 2.0e9`；
  - `ignoreForcedPlot = .true.`，关闭 FLASH 结束时的 forced plotfile。
- 资源申请约定（2026-12-02 修正）：
  - sbatch：`#SBATCH -N <nodes> --ntasks-per-node=48`，按满节点申请 CPU；
  - MPI rank：仅由 `srun -n <rank> ./flash4` 控制；
  - 不再渲染 `#SBATCH --ntasks=`。
- 新增关键修正：`-maxblocks=32768 → 4096`。Paramesh 的 `maxblocks` 实为**每进程块上限**，32768/进程在 48/96 rank 下导致启动阶段内存被杀；改为 4096/进程后满核与多节点均可通过。
- 短 benchmark（`tmax=1e-14`，`maxblocks=4096`）：
  - 1 节点 / `srun -n 48`：PASS，JobID `4989873`，evolution≈315.7 s / 26 steps；
  - 2 节点 / `srun -n 96`：PASS，JobID `4989893`，evolution≈170.4 s / 26 steps；
  - 4 节点 / `srun -n 192`：PASS，JobID `4989938`，evolution≈156.7 s / 26 steps。
  - 4 节点相对 2 节点仅快约 8%，但节点用量翻倍；按满节点计费不划算，因此 `scene.json` 仍默认 `ntasks=96`、`nodes=2`、`tasks_per_node=48`。

```bash
python -m flash.scenarios.core.entry.cli submit VTi_cartesian2d_one --run-id long06 --tmax 1e-10 --ntasks 96 --nodes 2 --tasks-per-node 48
```

`long06` / JobID `4989902` 在 t≈1.47 ps 触发 `hy_uhd_eigenParameters-A: Zero or imaginary sound speed` 而中止。随后改用更稳健的 `RiemannSolver=LLF`、`use_hybridOrder=.false.`、`cfl=0.1`；1 ps/96 rank 双节点短测 JobID `4990103` PASS。

最终 0.1 ns 作业为 `long07` / JobID `4990148`：`ReqTRES=cpu=96,node=2,billing=96`，运行行 `srun -n 96 ./flash4`，每 10 ps 一个 chk，plotfile 关闭。输入和当前日志已下载至 `analysis/hpc/long07/`；后台下载守护进程将在作业结束后自动下载全部 chk/plt/日志到本地 `output/` 与 `logs/`。

资源/MPI 测试记录见 `analysis/hpc/benchmark/benchmark_summary.md`。此前 `long01`–`long04` 均使用旧的 nodes-only 资源申请（`ReqTRES=cpu=1` 或双声明），已撤销并清空超算侧输入/输出/日志；其证据保留在 `analysis/hpc/benchmark/reset_and_cancel_record.txt`。

## 极短验证记录（2026-12-01）

- 4985699：编译失败，`Grid_getBlkIndexLimits` 未加入 `use Grid_interface, ONLY`；已修复。
- 4985702 / 4985756 / 4985780：48 任务运行步在启动阶段一半 rank 异常退出，未完成；4 任务复测用于定位。
- 4985770：`DRIVER_ABORT: Beam lens (partially) inside the domain!`；lens 从 `x=-0.03 cm` 移到域外 `-0.05 cm`。
- 4985791：`sim_targetHeight` 被写成整数字面量 `0`，运行时注册为 INTEGER；改为 `0.0`。
- 4985812：**PASS**，4 任务、`tmax=1e-13`，`STEP 4985812.0 COMPLETED`，`LOGFILE_END: FLASH run complete.`；产物含 `lasslab_hdf5_chk_0000`、`chk_0001`、`plt_cnt_0000`、`forced_hdf5_plt_cnt_0000`。

## HPC 结果下载与初步分析

```bash
# 下载 run 000008 全部产物（SFTP 字节数校验 + .part 原子改名）
python scripts/fetch_hpc_000008.py

# 用 output_pro 提取 2D AMR 场并绘图
python scripts/analyze_hpc_000008.py
```

本地文件树：

```text
analysis/hpc/000008/
├── raw/        # chk/plt 大文件（gitignore 排除）
├── logs/       # lasslab.log、作业 .out、作业 .sh（gitignore 排除）
├── figures/    # geometry_materials_chk0000.png、dens/tele/nele_evolution.png、centerline_evolution.png
└── tables/     # manifest.json、variables.json、frame_summary.csv、analysis_summary.md
```

分析口径：
- 变量通过 `flash.output_pro` 读取/派生；`nele` 由 output_pro 按 `ye * dens * NA` 给出，单位 `cm⁻³`。
- `tele` 在 output_pro/DATA_CONFIG 中原始单位为 K；图中按 `tele/11604.518` 转为 eV，表格同时记录 K/eV。
- 2D 图只取叶块（`node type == 1`），坐标按 output_pro 的 `x_global/y_global` 逐格展开；中心剖面为 `|y| <= 20 µm` 后按 x 分箱平均。
- `forced` plt 不作为时间序列帧；当前有效 chk 为 `chk_0000`（t=0）与 `chk_0001`（t≈1.0572e-13 s）。

## 初始帧 V/Ti 层修复记录（2026-12-01）

问题：旧初始帧中 Ti 在 `|y|<=80 µm` 仅 2/16 个 10 µm 分箱有效，V 层视觉上不可读。

修复：
- `Simulation_initBlock.F90` 改为**子胞重叠体积分数初始化**：即使格心不在 0.1 µm 的 V/Ti 薄层内，只要单元与层相交，也会写入正确的 `rho`、`Y_k` 和质量加权温度。
- 播种窗口修正为 `x∈[0, 2.5e-4] cm`（0–2.5 µm，覆盖 V/CH/Ti）与 `|y|<=1.0e-2 cm`（±100 µm）；播种次数 6，核心区达到 `lrefine=7`。
- 定量验收脚本：`scripts/verify_initial_frame.py`。
- 迭代脚本：`scripts/iterate_initial_frame.py`；下载脚本：`scripts/fetch_chk0000.py`。

```bash
# 小 tmax 迭代（生成→提交→下载 chk_0000→验收）
python scripts/iterate_initial_frame.py --max-rounds 6 --tmax 1e-16 --ntasks 4

# 恢复已提交但尚未解析 job_id 的轮次
python scripts/iterate_initial_frame.py --resume --max-rounds 6 --tmax 1e-16 --ntasks 4

# 单轮验收
python scripts/verify_initial_frame.py --chk <chk_0000> --out <round_dir>
```

结果：
- 基线 `round_00`（旧 chk）：FAIL，V 14/16、Ti 2/16、核心 `lrefine>=7` 比例 0。
- 修复后 `round_01` / `round_02`：PASS，V 16/16、Ti 16/16、核心 `lrefine>=7` 比例 0.974，`dens_shld_max=6.11`、`dens_targ_max=4.54`。
- 最终标准验证：`run_id=fixfinal`，JobID `4987215`，4 任务，`tmax=1e-13`，`STEP 4987215.0 COMPLETED`，`FLASH_JOB_DONE`；最终 `analysis/hpc/initial_fix/final/tables/verify_summary.md` 全部 PASS。
- 证据目录：`analysis/hpc/initial_fix/round_01/`、`round_02/`、`final/`；大文件均由局部 `.gitignore` 排除。
- 细 x 网格复测：`run_id=nx32`，JobID `4987368`，4 任务，`tmax=1e-16`；`analysis/hpc/initial_fix/nx32/tables/verify_summary.md` PASS，V/Ti 核心 x 单元数均为 5，满足 5–10 格要求。
