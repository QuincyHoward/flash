# inputs/<run_id>/

> 最后核对：2026-12-04 · commit 5970a5c

存放加密网格的 FLASH 输入快照与差异，不修改任何原始 `sim_input_si`。

- `baseline/`：原始输入只读快照 + `manifest.sha256`。
- `par/`：改动后的 `.par`（如 `lrefine_max`、`nblockx/nblocky`、`maxblocks`）。
- `patches/`：`Grid_markRefineDerefine.F90` 等源码差异补丁。
- `tables/`：EOS/不透明度表（通常用相对引用，不重复拷贝 `.cn4`）。
- `gen/`：`scene.json` 快照、生成命令与生成日志。
- `diff_from_baseline.md`：参数差异表与物理动机。

注意 `.cn4` 与 `*.F90` 被根 `.gitignore` 忽略，属于本地暂存，不入库。
