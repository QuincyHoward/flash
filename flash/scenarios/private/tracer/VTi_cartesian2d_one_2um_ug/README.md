# VTi_cartesian2d_one_2um_ug

> 最后核对：2026-12-04 · commit 5970a5c

`VTi_cartesian2d_one` 的 2 µm UG 均匀网格变体：**不使用 AMR**。

## 网格

- `setup`: `-2d +cartesian +ug -nofbs`
- 全域格数：`iGridSize=18750`、`jGridSize=1200`
- 域：x `[-300,75] µm`，y `[-600,600] µm`
- `dx = 375/18750 = 0.02 µm`
- `dy = 1200/1200 = 1.0 µm`
- `0.1 µm` 的 V/Ti 层由约 5 个 x 单元表达
- MPI：`iProcs=24`、`jProcs=4`，即 `96` 任务；UG 一块一进程，`mpiexec -n` 必须等于 96

## 物理

与 AMR 版本保持一致：

- 层序 He/V/CH/Ti/CH/He
- V/Ti 厚度均 `0.1 µm`
- 密度：V `6.11`、CH `1.0`、Ti `4.54`、He `1e-6`
- 82 点强度曲线按 `A=π(0.05 cm)^2` 换成 3D 等效功率
- 单束平顶光斑，半径 `500 µm`，lens 位于域外 `x=-0.05 cm`

材料初始化仍使用子胞重叠体积分数算法；UG 下没有 `Grid_markRefineDerefine.F90`，也不注册任何 `sim_refine*` 参数。

## 命令

```bash
python vti_cartesian2d_one_2um_ug.py gen --force --tmax 1e-13
python vti_cartesian2d_one_2um_ug.py validate --tmax 1e-13
python -m flash.scenarios.core.entry.cli submit VTi_cartesian2d_one_2um_ug --run-id ug01 --tmax 1e-13 --ntasks 96 --nodes 2 --tasks-per-node 48 --time-limit UNLIMITED
```

## 输出口径（2026-12-02 起）

- 唯一事实源是 `vti_cartesian2d_one_2um_ug.py::build_par()`，不要手改生成的 par。
- `checkpointFileIntervalTime=1e-11`，0.1 ns 测试产生约 11 个 chk（0、10、…、100 ps）。
- `plotFileIntervalTime=0.0`、`plotFileIntervalStep=2e9`、`ignoreForcedPlot=.true.`：不生成 plotfile / forced plot。
- `scene.json` 的 `archive_patterns` 只收 `*chk*` 与 `*.log`；`flash_unit` 含 `{run_id}`，并发作业按 run_id 隔离 SimulationMain 目录。
- 单个 chk 约 8.3 GB，0.1 ns 全程回传需预留 ≥120 GB。

## 节点策略

- 默认：`96 rank / 2 nodes / 48 tasks per node`，与 `iProcs=24`、`jProcs=4` 一致；`ug01` 与补测 `ugbm96b` 均验证可跑通。
- 实测最优：`192 rank / 4 nodes / 48 tasks per node`，拓扑由 `VTI_2UM_UG_IPROCS=48`、`VTI_2UM_UG_JPROCS=4` 生成。
- 并行赛跑：先统一预上传，再近乎同时提交；`ugbm192`（JobID 4990286）先完成，按约定立即取消 `ugbm96`（JobID 4990287）。
- 速度口径只比较 `lasslab.log` 的 FLASH monitor 时间：`ugbm192=1249.039 s`，补测 `ugbm96b=2136.666 s`，4 节点快约 41.5%。上传、生成、编译与轮询均不计入。
- 证据与结论：`analysis/hpc/benchmark_race/summary.md`、`analysis/hpc/benchmark_race/decision.json`。
- 正式 0.1 ns 采用 4 节点 / 192 rank；提交时使用 `--skip-input-upload` 仅适用于赛跑，正式作业按默认流程生成并上传输入。

## 0.1 ns 稳健性修正

- 第一次正式作业 `UG010` / JobID `4990437` 在 `t≈7.57 ps`、`step=423` 触发 `hy_uhd_eigenParameters-A: Zero or imaginary sound speed` 而中止（SLURM 终态 COMPLETED 但物理未跑到 tmax）。
- 已按 AMR 变体 `long06` 事故后的口径修正生成器：`cfl=0.1`、`RiemannSolver="LLF"`、`use_hybridOrder=.false.`；静态验证已通过。
- 重提交作业：`UG010b` / JobID `4990789`，仍为 4 节点 / 192 rank、`tmax=1e-10`、`time_limit=UNLIMITED`、仅 chk。

## HPC 极短测试记录

- 作业：`4987565`
- `run_id=ug01`
- 资源：96 MPI 任务，2 节点
- `tmax=1e-13`
- 状态：`COMPLETED`，`ExitCode=0:0`
- 日志确认：`exiting: reached max SimTime`、`FLASH_JOB_DONE`
- 远端产物：
  - `lasslab_hdf5_chk_0000`（8.3 GB）
  - `lasslab_hdf5_chk_0001`（8.3 GB）
  - `lasslab_hdf5_plt_cnt_0000`（1.1 GB）
  - `lasslab_forced_hdf5_plt_cnt_0000`（1.1 GB）
  - `lasslab.log`
- 本地日志证据：`analysis/hpc/ug01/logs/`

该记录是关闭 plotfile 之前的旧口径；新口径以 `analysis/hpc/ugbm96/`、`analysis/hpc/ugbm192/` 与 `analysis/hpc/UG010/` 为准。
