# 示踪层轨迹分析（VCH_ml_rTi2um）

> 最后核对：2026-12-04 · commit 5970a5c

## 口径

对每个 CH 示踪层 `tar1/tar2/tar3/tar4/tar6`：

1. `w = dens * tarX`；
2. 半高基准 `ref = median(w | tarX >= 0.5)`（排除激波壳对 max 的抬高）；
3. 取 `w >= 0.5*ref` 的最左/最右点，线性插值得到窗口 `[xl, xr]`（即 size）；
4. 在窗口内**按单元宽度加权求物理量平均**（不是参考场景的质心处插值）。

物理量：`dens`、该层 `dens*tarX`、`nele`（由 `ye*dens*N_A` 派生）、`tele/tion/trad`（eV）、`pres/pele/pion`（Mbar）、`zbar`、窗口宽度 `width_um`。CSV 同时记录 `xl/xr/xc/ref` 便于诊断。

## 复现

```bash
cd <repo>
# 从超算并行分包回收 chk（线程内复用会话、字节校验、收敛遍；不下载 plt）
python flash/scenarios/private/tracer/VCH_ml_rTi2um/src/analysis/fetch_hpc_chk_parallel.py \
  --remote-dir '<远端 outputfiles_* 绝对路径>' --workers 6 --include-log
# 全量分析（指定 HPC run，避免混入本地短跑；也可不带 --run-dir 扫全部）
python flash/scenarios/private/tracer/VCH_ml_rTi2um/src/analysis/tracer_track.py \
  --run-dir flash/scenarios/private/tracer/VCH_ml_rTi2um/flash_output/outputfiles/run_hpc_1p6ns --workers 8
# 一量一图，五个 tar 不同线型
python flash/scenarios/private/tracer/VCH_ml_rTi2um/src/analysis/plot_tracer_tracks.py
```

产物：
- `data/tracer_series.csv` — 长表，每行 = 一帧 × 一个 tar
- `figures/fig_<quantity>_vs_t.png` — 每个物理量一张图（11 张）

## 本次 HPC 实测（2026-12-02）

- 作业 4989401，`v5_192` 分区**每节点 48 核**（该分区 `--ntasks=192` 会报 node configuration 不可用），满核 `--ntasks=48`，walltime 24:00:00，仿真 1.6 ns。
- 下载 161 个 chk（中位间隔 10.00002 ps，0→1.600012 ns）+ 1 个日志，0 plt、0 `.part` 残留，6 线程零失败。
- 分析 CSV 805 行（5 tar × 161 帧），0 NaN；初始帧窗口平均：`tar2=4.54 g/cm³`，其余 tar=1.0。

## 模块

- `fetch_hpc_chk_parallel.py` — 并行分包下载（动态路由、6 线程、字节校验、收敛遍）
- `tracer_io.py` — chk 读取（AMR 只取叶块、逐块重建 x 与单元宽度）、派生量、时间轴
- `tracer_track.py` — 半高窗口 / 加权区域平均 / 并行逐帧处理
- `plot_tracer_tracks.py` — 一量一图绘制
