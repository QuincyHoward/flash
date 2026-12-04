# 加密网格试验暂存区

> 最后核对：2026-12-04 · commit 5970a5c

本次只预留目录与命名规范，**不生成、不运行**加密网格作业。后续每次试验用一个 `run_id`，输入快照、运行输出、同口径诊断和结论分别落到固定位置，便于与原始网格逐帧对比“亮包是否仍存在”。

## 目录职责

```text
refined_grid/
├── README.md               本说明
├── registry.csv            run_id | 基准场景 | 改动项 | 作业状态 | 输出 chk 路径 | 对比结论
├── inputs/<run_id>/        加密网格的 FLASH 输入快照与参数差异
├── runs/<run_id>/          回收的 chk/plt/log 文件（直接放本层）+ job/ 元数据（大文件，不入库）
├── analysis/<run_id>/      用 diag_cyl2d 同口径提取的 PNG/MP4/表格/对比图
└── notes/                  方案、网格参数差异、运行状态与结论模板
```

## run_id 约定

- 形如 `cyl2d_r9_wide`、`cyl2d_one_r9_wide`：`r9` 表示 `lrefine_max=9`，`<tag>` 描述方案。
- 同一加密方案在两个柱坐标场景上成对运行，使用同一个 `<tag>`，便于对照。
- `registry.csv` 每行对应一个 `run_id`，记录基准场景、改动项、作业号/状态、chk 路径与结论摘要。

## 工作流（后续）

1. 把原始 `sim_input_si` 只读快照复制到 `inputs/<run_id>/baseline/`，计算 `manifest.sha256`。
2. 在 `inputs/<run_id>/` 保存改动后的 `.par`、`patches/`（如 `Grid_markRefineDerefine.F90` 差异）、`gen/`（生成命令与 scene.json 快照）、`diff_from_baseline.md`。
3. 作业提交脚本与探针记录放 `runs/<run_id>/job/`；`fetch_results.py --kind chk|plt|log` 把输出并行回收到 `runs/<run_id>/`（字节校验 + `.part` 原子改名 + 失败收敛），`--kind input` 从 `submission.json` 的 `source_dir/script_path` 并行回收远端实际运行的输入快照与提交脚本，并与 `inputs/<run_id>/sim_input_si` 做 SHA256 一致性核对（结果写 `job/input_compare.json`）。
4. 用 `compare_frames.py --stride 1` 在同一窗口、同一字段、同一固定色标下逐帧对比：`metrics.csv` 为分布指标，`blob_frames.csv/blob_tracks.csv/blob_summary.json` 为亮包候选与生命周期轨迹；`html_report.py` 生成自包含 `reports/blob_behavior_report.html`。
5. 在 `notes/<run_id>_job.md` 记录作业状态、下载统计与结论；现象边界见 HTML 报告，物理来源仍需结合 depo 场与流体演化判断。

## Git 注意

根 `.gitignore` 已忽略 `**/runs/`、`*.png`、`*.mp4`、`*.log`、`*.cn4`、`**/out*/` 等。`runs/` 整个目录默认不入库（有意为之）；需要跟踪的规则说明请写在上一级可读的 Markdown 中，文件级反选无法穿透被忽略的父目录。
