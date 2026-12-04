# analysis/<run_id>/

> 最后核对：2026-12-04 · commit 5970a5c

用 `diag_cyl2d` 的同口径流程处理加密网格 chk，产物与原网格 `../outputs/` 可直接对照。

建议结构：

```text
analysis/<run_id>/
├── frames/<scene>/<field>/chkXXXX.png
├── videos/<scene>_<field>_32s.mp4
├── tables/{frame_manifest.csv,color_scales.json,validation.json}
└── comparison/             # 与原网格的亮包时刻/位置/强度对比图与表
```

色标口径需与原网格一致；若加密后格宽变化导致正有限值范围偏移，应在 `comparison/` 中同时保留“同一固定色标”和“自适应色标”两种对照，并写明原因。
