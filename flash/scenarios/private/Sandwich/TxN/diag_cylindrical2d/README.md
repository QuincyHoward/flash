# cylindrical2d 亮包逐帧诊断

> 最后核对：2026-12-04 · commit 5970a5c

针对 `SandwichTxN_cylindrical2d` 与 `SandwichTxN_cylindrical2d_one` 的“上方亮包”做逐帧观察：从原始 chk 叶块提取局部放大 PNG，并由 PNG 直接编码 32 秒 MP4。后续加密网格试验的输入/输出暂存于本目录的 `refined_grid/`。

## 只读边界

- 只读：`../hpc_results`、`../analysis_2d`、各场景 `sim_input_si`。
- 只写：本目录 `outputs/` 与 `refined_grid/`。
- 所有新文件都在 `TxN/diag_cylindrical2d` 内，不污染仓库其他位置。

## 数据口径

- 窗口沿用 `analysis_2d/diag_py/txn_diag/plotting.py::raw_vs_box_zoom` 左图：`band_x=125 µm, half_x=25 µm, half_axial=12 µm`，即 `r∈[100,150] µm, z∈[-12,12] µm`；红框为 ±5 µm 带。
- 只画 `output_pro` 直接读取的 chk 叶块；不做 yt `ds.box` 选区。
- 绘图不再是散点：在窗口内把逐格派生量投影到规则网格，在 log 空间做 4 邻域 IDW 插值并轻度高斯平滑（`sigma=0.8`），整幅区域为连续平滑彩图，便于逐帧与视频观看。柱坐标轴标为 r/z，笛卡尔为 x/y。
- 先逐格派生、后筛选绘图。字段目录与口径：

| 目录 | 含义 |
|---|---|
| `tele_eV` | 用户所说 `tele`；原生 `tele[K] / 11604.518` |
| `nele` | `ye * dens * NA` |
| `zbar` | `ye / sumy`（`sumy<=0` 置 0） |
| `dens` | FLASH 原生总密度 |
| `dens_targ` | `dens * targ`（Si 组分密度） |
| `dens_poly` | `dens * poly`（CH 组分密度；本诊断区本地派生，未修改 output_pro） |

- 色标：每个物理量用抽样帧（默认每 8 帧取 1 帧）的 0.5%~99.5% 正有限值作为**全时段固定对数色标**，避免逐帧自动缩放掩盖亮包演化。`--autoscale` 可切回逐帧自适应，与 Notebook 原图对照。
- 视频：按 chk 编号排序，帧率 `帧数/32`，默认 161 帧时约 5.03125 fps，视频时长约 32 秒；四个二维场景 × 六个物理量，共 24 个 MP4，均由平滑 PNG 重做。

## 运行

在仓库虚拟环境中执行（需 `h5py/matplotlib/yt/imageio-ffmpeg`）：

```powershell
cd flash/scenarios/private/Sandwich/TxN/diag_cylindrical2d
<repo>/.venv-win/Scripts/python.exe -m diag_cyl2d.cli smoke
<repo>/.venv-win/Scripts/python.exe -m diag_cyl2d.cli all --workers 4
```

子命令：`smoke`（3 帧冒烟）、`frames`、`videos`、`report`、`verify`、`all`。可选 `--limit N`、`--refresh`、`--autoscale`、`--no-video`。缺少编码依赖时提示：`pip install imageio-ffmpeg`。

## 文件树

```text
diag_cylindrical2d/
├── README.md
├── diag_cyl2d/                 # 源码（不要放到 scripts/ 或 outputs/，会被 .gitignore 吞掉）
│   ├── config.py               # 场景、字段、窗口、色标抽样、视频时长
│   ├── paths.py                # 复用 txn_diag 定位 chk；定义产物落点
│   ├── fields.py               # 本地派生 dens_poly、字段标签
│   ├── extract.py              # 单帧读取/派生 + 进程池并行编排
│   ├── render.py               # 固定色标 + IDW 连续插值平滑 PNG
│   ├── manifest.py             # CSV/JSON 落盘
│   ├── video.py                # PNG → 32s MP4
│   ├── verify.py               # PNG/MP4/清单完整性校验
│   ├── report.py               # 诊断报告
│   ├── blob_behavior.py        # 亮包候选检测 + 跨帧轨迹 + 行为表格
│   └── cli.py                  # 命令行入口
├── refined_grid/               # 加密网格输入/输出/分析暂存；tools/ 为可复用脚本
├── outputs/                    # 有意被 .gitignore 忽略的产物区
│   ├── frames/<scene>/<field>/chkXXXX.png
│   ├── videos/<scene>_<field>_32s.mp4
│   ├── tables/{frame_manifest.csv,color_scales.json,validation.json}
│   └── reports/zoom_blob_diagnosis.md
```

## 加密网格作业（run_id=950011，已完成并回收）

950010（lrefine_max=10）因速度过慢已取消并清理，保留历史记录；950011 仅 `lrefine_max` 8→9，双节点 64 任务（每节点 32 rank），其余参数不变（含 `maxblocks` 未变的风险）。作业 `sacct=COMPLETED`，163 个 chk 已全部回收。脚本位于 `refined_grid/tools/`：

```powershell
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.fetch_results --run-id 950011 --kind input --workers 4
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.fetch_results --run-id 950011 --kind chk --workers 6
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.fetch_results --run-id 950011 --kind plt --workers 4
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.fetch_results --run-id 950011 --kind log --workers 2
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.compare_frames --config refined_grid/runs/950011/job/config_full.json --workers 4 --stride 1
<repo>/.venv-win/Scripts/python.exe -m refined_grid.tools.html_report --config refined_grid/runs/950011/job/config_full.json
```

产物：`refined_grid/analysis/950011/tables/{metrics.csv,blob_frames.csv,blob_tracks.csv,blob_summary.json}` 与自包含 HTML 报告 `refined_grid/analysis/950011/reports/blob_behavior_report.html`（内嵌时序图与代表帧并排图）。`diag_cyl2d.cli` 的 `frames/videos/report/verify/all` 支持 `--scene`、`--chk-root`、`--output-root`，可单独处理外部 chk 目录。作业与回收细节见 `refined_grid/notes/950011_job.md`；已取消作业见 `950010_job.md`。

## 结论边界

原始 chk 与 yt 选区图中亮包位置一致，故不是选区或绘图伪影；3Din2D 下不同半径带穿过不同离轴束沉积/流体结构，出现局部高密度/高温区是合理的。但仅凭图像不能判定物理来源，需结合该时刻 `depo` 与流体演化进一步判断。详见 `outputs/reports/zoom_blob_diagnosis.md` 与 `refined_grid/analysis/950011/reports/blob_behavior_report.html`。
