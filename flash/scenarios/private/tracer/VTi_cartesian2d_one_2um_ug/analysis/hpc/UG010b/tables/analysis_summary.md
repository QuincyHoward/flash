# VTi_cartesian2d_one_2um_ug — 0.1 ns 阶段性记录

## 结论

**0.1 ns 仿真尚未完成。** 两次正式尝试都在约 7 ps 触发 `hy_uhd_eigenParameters-A: Zero or imaginary sound speed` 而中止，未达到 `tmax=1e-10`。已按用户新要求完成批量回传与初始帧绘图分析。

| 尝试 | JobID | 资源 | 中止时刻 | 中止步 | SLURM Elapsed | 结果 |
|---|---:|---|---:|---:|---|---|
| UG010 | 4990437 | 192 rank / 4 节点 | 7.5706e-12 s | 423 | 03:16:16 | DRIVER_ABORT |
| UG010b | 4990789 | 192 rank / 4 节点 | 7.2519e-12 s | 1299 | 09:39:11 | DRIVER_ABORT（LLF/cfl=0.1 后仍发生） |

## 节点策略（已完成）

短测赛跑：先上传两套输入，再近乎同时提交，先结束者达标后立即取消另一个。

| 候选 | JobID | 节点 | rank | iProcs×jProcs | FLASH monitor (s) | 状态 |
|---|---:|---:|---:|---|---:|---|
| ugbm96（赛跑中被取消） | 4990287 | 2 | 96 | 24×4 | — | CANCELLED |
| ugbm192（先结束） | 4990286 | 4 | 192 | 48×4 | 1249.039 | PASS |
| ugbm96b（补测） | 4990312 | 2 | 96 | 24×4 | 2136.666 | PASS |

4 节点 / 192 rank 比 2 节点快约 **41.5%**，正式测试采用 4 节点。速度只比较 FLASH monitor 时间，忽略上传、生成、编译与轮询。

## 批量回传（已完成）

使用 `scripts/fetch_hpc_run.py`，每文件独立 SFTP 连接、`.part` 原子改名、逐文件字节数校验、`workers=4`。

| run_id | 回传文件 | 失败 | chk | 本地目录 |
|---|---:|---:|---:|---|
| UG010 | 15 | 0 | 1（`chk_0000`，t=0） | `analysis/hpc/UG010/` |
| UG010b | 15 | 0 | 1（`chk_0000`，t=0） | `analysis/hpc/UG010b/` |

两次都只归档了 `chk_0000`，因为物理在第一个 10 ps checkpoint 之前中止。输入、日志、作业脚本、manifest 均已回传。

## 初步绘图分析（已完成）

脚本：`scripts/analyze_hpc_run.py`。UG 单帧约 22.5M 格点，采用 h5py 步长切片降采样（约 12 万点），`nele` 由 `output_pro.DataCalculator` 派生。

产物：

- `analysis/hpc/UG010b/figures/lasslab_hdf5_chk_0000_overview.png`
- `analysis/hpc/UG010b/figures/lasslab_hdf5_chk_0000_materials.png`
- `analysis/hpc/UG010b/figures/centerline.png`
- `analysis/hpc/UG010b/tables/frame_summary.csv`
- UG010 同样有一套对照图与表。

初始帧观察：

- 层序与材料分布正确：He 腔 → V(0.1 µm) → CH(2 µm) → Ti(0.1 µm) → CH(50 µm) → He；V/Ti 在全域 375 µm 尺度上太薄，只在中心剖面图可见窄峰。
- `dens`：He 腔约 1e-6 g/cm³，CH 平台约 1 g/cm³，V/Ti 峰值分别约 6.11 / 4.54 g/cm³。
- `tele`：全域约 0.025 eV（对应 290 K），V/Ti 处有窄峰。
- `nele`：CH 区约 6e21 cm⁻³，局部峰值约 1.8e23 cm⁻³。
- 因只有 t=0 帧，无法给出随时间演化结论。

## 后续待定

需要在 0.1 ns 重跑前进一步解决 `hy_uhd` 零/虚声速：候选方向包括更低 CFL、更耗散的 slope limiter/flux、关闭 `use_avisc` 或调整 `dt_diff_factor`；这属于对原计划的暂停与新方案决策，需确认后再提交新的长作业。
