# TxN 二维 AMR / 1D-2D 诊断 Notebook

> 最后核对：2026-12-04 · commit 5970a5c

本目录是 `TxN/analysis_2d/diag_py` 分析产物区。所有原始数据目录（`hpc_results`、`SandwichTxN`、`analysis_2d/scripts|results|figures`）只读，不做任何修改。

## 运行

```powershell
cd <repo>
.\.venv-win\Scripts\python.exe -m pip install -e ".[full]"
.\.venv-win\Scripts\python.exe -m pip install ipykernel nbformat
.\.venv-win\Scripts\python.exe -m ipykernel install --user --name flash-sim-win --display-name "Python (flash-sim .venv-win)"
# VS Code: 打开 ipynb 后选择内核 Python (flash-sim .venv-win)
# 若要用浏览器版 Jupyter，再安装 notebook: .\.venv-win\Scripts\python.exe -m pip install notebook
```

依赖：`yt>=4.1`、`h5py`、`numpy`、`matplotlib`；Notebook 内核需要 `ipykernel`/`jupyter`。已在本项目 `.venv-win` 中安装并注册内核 `flash-sim-win`（显示名 `Python (flash-sim .venv-win)`）。

打开 Notebook 后请在右上角选择 `Python (flash-sim .venv-win)` / `flash-sim-win`，不要使用系统 Python 或 Anaconda 内核。首个代码单元会打印 `sys.executable`，正确路径应指向本仓库的 `.venv-win\Scripts\python.exe`；若不是，请切换内核并 `Restart Kernel and Run All Cells`。

若只需先验证流程，可在执行构建单元前把 `SMOKE = True`，或在启动进程时设置 `TXN_SMOKE=1`；默认全量（一维 299 帧 + 四场景各 161 帧 × 4 带）。首个单元已显式启用 `%matplotlib inline`，图像会嵌入 Notebook 输出，同时保存到 `outputs/figures/`。

## 文件树

```text
diag_py/
├── TxN_2D_AMR_and_1D2D_demo.ipynb   主演示
├── txn_diag/
│   ├── paths.py                      路径、场景、run_id、缓存目录
│   ├── definitions.py                公式/判据溯源表与常量（唯一定义源）
│   ├── raw_chk.py                    output_pro 读取 + yt 带状选区封装
│   ├── bands.py                      逐格派生、分箱、区域统计、AMR 诊断
│   ├── metrics.py                    一维同口径指标、冲击波筛选、对比表
│   ├── plotting.py                   原图叠加、逐格散点、AMR 图、四场景图
│   └── runner.py                     并行编排、分片缓存、冒烟开关
└── outputs/
    ├── cache/                        原始 chk 实时提取的分帧缓存
    ├── figures/                      Notebook 生成的图
    └── tables/                       公式溯源、AMR 诊断、1D/2D 对比表
```

## 数据口径（必须遵守）

1. 全部数据从 chk 实时读取；缓存只保存本程序刚从 chk 派生的结果，不读取 `analysis_2d/results` 下旧 npz 作为数据源。
2. 读取优先复用 `output_pro`：二维用 `FlashHDF5File.read_var/read_dataset` 与 `DataCalculator`，一维用现有 `chk_io.read_frame`（内部调用 output_pro 的 `ion_coupling_parameter`/`electron_degeneracy_parameter`）；yt 只用于 `ds.box + create_profile` 这一旧提取流程的复现。
3. 所有派生量先逐格计算，再对区域/带内格元求平均。不存在 `mean_ye` 这一一维定义；任何先平均再派生的公式都不列入公式溯源表。
4. 温度 FLASH 原生为 K；`tele_eV = tele/11604.518`。一维 `Gamma_i`/`Theta_e` 使用 `flash_hdf5.py:501-540` 的 CGS 公式与常量。
5. Si 区域用 `dens_targ` 的最外围半高：有 `targ>=0.5` 格元时基准为 `0.5 × median(dens_targ|targ>=0.5)`，否则退化为 `0.5 × max(dens_targ)`。区域平均只在该半高外缘之间的轴向区间内计算，不再叠加 `targ>=0.5` 硬掩码，因此所有时刻都有定义。
6. 柱坐标场景 yt 轴向字段为 `('index','z')`、横向字段为 `('index','r')`；README/par 对扭转轴的描述有分歧，本包不臆断，只沿用旧提取脚本的坐标选择并标注待核对。

## 主要输出

- `outputs/figures/raw_map_*.png`：原始 AMR 叶块场图（对数色标）+ 四条带选区。
- `outputs/figures/cells_vs_profile_multitime_*.png`：多时刻逐格散点与逐格派生后带状均值（对数 y、分面独立 y 范围）。
- `outputs/figures/raw_vs_box_zoom_*.png`：output_pro 原始叶块读取与 yt `ds.box` 选区的局部放大对比（nele/tele/zbar）。
- `outputs/figures/amr_levels_*.png`、`bin_sensitivity_*.png`：AMR 层级与分箱敏感性。
- `outputs/figures/four_scenes_region_summary.png`、`interface_motion_four_scenes.png`、`areal_density_four_scenes.png`：四场景并列与一维对比。
- `outputs/tables/formula_trace.csv`、`amr_diagnostics.csv`、`comparison_1d_2d_live.csv`、`si_region_live.csv`、`interface_validity.csv`、`areal_density_live.csv`。
