# notes/

> 最后核对：2026-12-04 · commit 5970a5c

记录加密网格方案与结论，建议按以下模板建档：

- `001_refine_plan.md`：为什么加密、改哪些参数（`lrefine_max`、`nblockx/y`、`maxblocks`、细化区域）、预期影响。
- `findings.md`：加密后亮包是否仍出现；出现时刻、r/z 位置、强度与原网格的差异；是否仍不能判定物理来源。
- 每次试验更新 `../registry.csv` 对应行，保证 run_id 可追溯。
