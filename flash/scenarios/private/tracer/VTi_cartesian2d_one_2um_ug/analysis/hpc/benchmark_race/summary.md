# UG 96/192 并行赛跑短测结论

- 生成时间：2026-12-02T12:30:00+00:00
- 赛跑方式：先统一预上传两套输入，再用 Barrier 近乎同时提交；先结束者达标后立即 `scancel` 另一个。
- 先结束：ugbm192（JobID 4990286），随即取消 ugbm96（JobID 4990287）。
- 速度口径：只比较 `lasslab.log` 的 `seconds in monitoring period`，忽略上传、生成、编译与轮询时间。

| 候选 | run_id | JobID | 节点 | rank | iProcs×jProcs | FLASH monitor (s) | 状态 |
|---|---|---:|---:|---:|---|---:|---|
| 96 rank 基线（赛跑中被取消） | ugbm96 | 4990287 | 2 | 96 | 24×4 | — | CANCELLED |
| 192 rank 候选 | ugbm192 | 4990286 | 4 | 192 | 48×4 | 1249.039 | COMPLETED / PASS |
| 96 rank 补测 | ugbm96b | 4990312 | 2 | 96 | 24×4 | 2136.666 | COMPLETED / PASS |

- 最快：ugbm192
- 相对 96 rank 补测收益：41.5%
- 正式测试采用：**192 rank / 4 nodes / 48 tasks per node**
- 正式测试拓扑：`VTI_2UM_UG_IPROCS=48`、`VTI_2UM_UG_JPROCS=4`

证据目录：`analysis/hpc/ugbm96/`、`analysis/hpc/ugbm192/`、`analysis/hpc/ugbm96b/`；结构化结论：`decision.json`。
