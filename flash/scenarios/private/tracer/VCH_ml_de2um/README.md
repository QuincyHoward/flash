# VCH_ml_de2um — V/CH 多薄层示踪靶（2 µm CH 层高密度变体）

> 最后核对：2026-12-04 · commit 5970a5c

**一句话职责**：与 `VCH_ml` 仅有一处物理差异的密度对照场景——位于 2 µm 的 CH 示踪薄层 `tar2`（x=2.0–2.1 µm）密度由 1.0 g/cm³ 改为 4.54 g/cm³，材料仍为 CH。

## 物理构型

- 基准：`VCH_ml`（CH 基体 + V 屏蔽层，1D 多薄层示踪靶）
- 唯一差异：`tar2` 的 `rho = 4.54 g/cm³`；`file = CH-QC-1-001.cn4`、`A = 6.509`、`Z = 3.5`、`radius_param = sim_tar2Radius` 均保持不变
- 其余层（cham/shld/samp/tar1/tar3/tar4/tar6）密度与材料、几何、激光、MGD 10 群辐射、EOS/不透明度表绑定与基准完全一致
- 4.54 g/cm³ 取常温常压 Ti 的密度值，但本变体**不切换材料**，用于单独研究密度效应

## 输出设置

- 正式 `tmax = 1.6e-9 s`（1.6 ns）
- **只保存 chk，不保存 plt**（沿用 `VTi_cartesian2d_one` 已验证组合）：`checkpointFileIntervalTime = 1e-11`（每 10 ps）、`checkpointFileIntervalStep = 2e9`；`plotFileIntervalTime = 0`、`plotFileIntervalStep = 2e9`；`ignoreForcedPlot = .true.`（关闭 tmax 结束时的 forced plotfile）
- FLASH 的 `*IntervalTime` 与 `*IntervalStep` 是 OR 双触发，两个通道都必须关闭；par 一致性守卫 `_par_settings_ok()` 同时校验这些键与 tmax，不符则自动重生成输入

## 运行

```bash
# 本地 WSL
python -m flash.scenarios.core.entry.cli run VCH_ml_de2um --mode wsl

# 超算分阶段：上传 → 提交 → 轮询 → 下载（chk-only 全量）
python flash/scenarios/private/tracer/VCH_ml_de2um/VCH_ml_de2um.py upload
python flash/scenarios/private/tracer/VCH_ml_de2um/VCH_ml_de2um.py submit
python flash/scenarios/private/tracer/VCH_ml_de2um/VCH_ml_de2um.py monitor --wait 21600
python flash/scenarios/private/tracer/VCH_ml_de2um/VCH_ml_de2um.py download
```

## 本地极短验证

```bash
python flash/scenarios/private/tracer/VCH_ml_de2um/VCH_ml_de2um.py --tmax 1e-11
```

PASS 判据：进程 exit 0、产出本次 `chk_0000`、chk 运行时参数中 `sim_rhoTar2=4.54` 且 `ms_tar2A=6.509` / `ms_tar2Z=3.5` 不变；初始帧剖面中 `tar2` 区间均值约 4.54 g/cm³、其余 tar 层约 1.0 g/cm³；无常规 plt 文件、相邻 chk 时间间隔约 10 ps。

## 示踪层轨迹分析

分析脚本位于 `src/analysis/`，读取下载的 chk，对每个 `tar1/tar2/tar3/tar4/tar6` 用 `dens*tarX` 左右半高确定窗口，在窗口内按单元宽度加权求物理量平均：

```bash
python flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/tracer_track.py
python flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/plot_tracer_tracks.py
```

产物：`data/tracer_series.csv`（逐帧逐层）与 `figures/fig_<quantity>_vs_t.png`（一个物理量一张图，五个 tar 不同线型）。

**上级导航**：[VCH_ml](../VCH_ml/README.md)
