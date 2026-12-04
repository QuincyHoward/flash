# SandwichTxN_cylindrical2d 网格细化升级（run_id=950011）

- 目标：验证原放大图中亮包在更高分辨率下是否仍存在。
- 唯一参数改动：`lrefine_max` 8 → 9；其余（含 `maxblocks=8192`）不变。
- 风险：细化区理论格数增加，`maxblocks` 不变可能 block 不足 abort；若发生，先报告并等待确认，不擅自改其他参数。
- 提交：nodes=2、ntasks=64（每节点 32 rank，按实测避开 48 rank 过载），tmax=1.6 ns。
- 跟踪：提交后单次探针 + 宿主轮询约 30 分钟，仍在运行则退出等待唤醒。
