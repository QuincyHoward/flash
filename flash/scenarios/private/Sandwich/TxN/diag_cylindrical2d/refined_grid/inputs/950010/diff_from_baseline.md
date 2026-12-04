# 与 baseline 输入的差异

场景 `SandwichTxN_cylindrical2d`，run_id `950010`。仅修改 `sandwich_txn_cylindrical2d.par` 中的一行
（同步更新该行注释里的网格分辨率数值，非参数变更）：

```diff
--- baseline.par
+++ refined.par
@@ -304,7 +304,7 @@
 ymax = 0.045                                                                 # domain top edge [cm]
 nblockx = 12                                                                 # number of blocks along x
 nblocky = 8                                                                  # number of blocks along y
-lrefine_max = 8                                                              # res = dir_delta/(nxb*nblock*2^(lrefine_max-1)) = 3.662109e-06 cm
+lrefine_max = 10                                                              # res = dir_delta/(nxb*nblock*2^(lrefine_max-1)) = 9.155273e-07 cm
 lrefine_min = 1                                                              # res = dir_delta/(nxb*nblock*2^(lrefine_min-1)) = 4.687500e-04 cm
 
 ##########################
```

结论：`diff` 中只有 2 行变更（一删一增），均为 `lrefine_max` 行；`maxblocks=8192`、`nblockx/nblocky=12/8`、`tmax=1.6ns`、`dtmax`、激光与 EOS/AMR 细化区保持不变。

风险：`lrefine_max` 8→10 使目标区理论格数约增为 4 倍，`maxblocks=8192` 未变，存在 block 不足导致 abort 的风险；本次按用户要求不修改其他参数。
