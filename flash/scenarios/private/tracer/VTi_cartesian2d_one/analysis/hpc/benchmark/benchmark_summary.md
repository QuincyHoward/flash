# MPI rank benchmark 汇总

资源约定：`#SBATCH -N <nodes> --ntasks-per-node=48`；MPI rank 仅由 `srun -n <rank> ./flash4` 控制。

| rank | nodes | tasks/node | JobID | wall | monitor(s) | steps | status | killed |
|---:|---:|---:|---|---|---:|---:|---|---:|
| 8 | 1 | 48 | 4989716 | 0:0 | 2944.7 | 49 | PASS | 0 |
| 12 | 1 | 48 | 4989627 | 0:0 | 1893.3 | 49 | FAIL | 0 |
| 16 | 1 | 48 | 4989614 | 0:0 | N/A | None | FAIL | 3 |
| 24 | 1 | 48 | 4989612 | 0:0 | N/A | None | FAIL | 13 |
| 48 | 1 | 48 | 4989566 | 0:0 | N/A | None | FAIL | 35 |
| 48 | 1 | 48 | 4989873 | 0:0 | 315.7 | 26 | PASS | 0 |
| 96 | 2 | 48 | 4989893 | 0:0 | 170.4 | 26 | PASS | 0 |
| 192 | 4 | 48 | 4989938 | 0:0 | 156.7 | 26 | PASS | 0 |

最快稳定配置：192 rank / 4 节点 / tasks_per_node=48，monitor=156.7s，steps=26。
