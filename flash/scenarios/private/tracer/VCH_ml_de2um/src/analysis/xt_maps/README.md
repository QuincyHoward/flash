# VCH_ml_de2um 物理量 x-t 彩图

> 最后核对：2026-12-04 · commit 5970a5c

横轴为线性位置 [µm]，纵轴为线性时间 [ns]，颜色表示物理量。独立于 `../figures/` 的时间线图，不覆盖旧图。

## 复现

```bash
cd <repo>
python flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/xt_maps/plot_xt_maps.py --workers 8
# 调整范围/重建缓存（例：靶区局部放大）：
python flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/xt_maps/plot_xt_maps.py --x-range -1 10 --nx 1024 --rebuild --workers 8
```

默认读取本地 HPC 长跑 `flash_output/outputfiles/run_hpc_1p6ns`（161 chk，0→1.600 ns），x 范围为**仿真全域** `[-400, 100] µm`（对应 xmin=-0.04 cm / xmax=0.01 cm），8192 个网格点（约 0.061 µm/点，足以分辨 0.1 µm 薄层）。AMR 叶块坐标重建复用 `tracer_io.py`，逐格场用 `np.interp` 插值到统一网格，时间轴取 chk 真实仿真时间，用 `pcolormesh` + 真实时间边界绘制（禁止 imshow）。

每张图均叠加 **tar2 动态半高边界**（白/黑虚线）：每帧由 `dens*tar2` 的左右半高确定，直接读取 `../data/tracer_series_ext.csv` 的 tar2 行 `xl_um/xr_um`（非固定 2.0/2.1 µm）。压力系列 `pres/pele/pion/prad` 统一 LogNorm；能量密度图 `rho_eele/rho_eion/rho_erad/rho_eint/rho_ener` 显示 `ρ·e [erg/cm³]`（由比能乘密度得到），也用 LogNorm。

## 色标

- **对数色标（LogNorm）**：`dens`、`dens_tar`、`nele`、`tele_eV`、`pres_Mbar`、`pele_Mbar`、`pion_Mbar`
- **线性色标（Normalize）**：`tion_eV`、`trad_eV`、`zbar`、`width_um`

色标范围取有限值 2–98 分位数，避免极端值压扁；对数色标屏蔽非正值。`dens_tar` 为五个 tar 的 `max(dens*tarX)` 合成场；`width_um` 由 `../data/tracer_series.csv` 的 `[xl_um, xr_um, width_um]` 在对应半高窗口内填值、窗口外置 NaN。

## 产物

- `data/xt_fields.npz` — 缓存：时间轴、x 网格、11 个二维场 `(n_time, n_x)`
- `figures/fig_<quantity>_xt.png` — 11 张 x-t 彩图
