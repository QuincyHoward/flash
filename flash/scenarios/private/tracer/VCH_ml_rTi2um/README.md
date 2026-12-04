# VCH_ml_rTi2um — V/CH 多薄层示踪靶（rTi CH 材料变体）

> 最后核对：2026-12-04 · commit 5970a5c

**一句话职责**：与 `VCH_ml_de2um` 的唯一差异是所有 CH 物种的 EOS/不透明度表由 `CH-QC-1-001.cn4` 改为 `CH-QC-1-001_rTi.cn4`；几何、密度、物种、激光、MGD 10 群辐射、A/Z 与输出设置均保持不变。

## 物理构型

- 基准：`VCH_ml_de2um`
- 唯一差异：CH 表替换为本地副本 `CH-QC-1-001_rTi.cn4`（不注册全局材料表）
- 不变：`tar2` 密度仍为 `4.54 g/cm³`；其余 CH 层为 `1.0 g/cm³`；`A=6.509`、`Z=3.5` 不变
- 不变：8 物种 12 区、V 屏蔽层、82 点激光脉冲、MGD 10 群辐射、chk-only 输出

## 运行

```bash
# 本地 WSL（默认 tmax=1.6e-9）
python -m flash.scenarios.private.tracer.VCH_ml_rTi2um.VCH_ml_rTi2um

# 超算极短验证（tmax=1e-11；walltime 不设限）
python flash/scenarios/private/tracer/VCH_ml_rTi2um/VCH_ml_rTi2um.py --tmax 1e-11 upload
python flash/scenarios/private/tracer/VCH_ml_rTi2um/VCH_ml_rTi2um.py --tmax 1e-11 submit
python flash/scenarios/private/tracer/VCH_ml_rTi2um/VCH_ml_rTi2um.py --tmax 1e-11 monitor --wait 21600
python flash/scenarios/private/tracer/VCH_ml_rTi2um/VCH_ml_rTi2um.py --tmax 1e-11 download
```

阶段命令会强制 `hpc-remote`。每次 staged 调用都需带同一个 `--tmax`，否则 par 守卫会按默认 `1.6e-9` 重新生成输入。

## 验收要点

- `flash_input/` 中所有 CH 物种 par 绑定均指向 `CH-QC-1-001_rTi.cn4`，无 `CH-QC-1-001.cn4` 残留。
- 非 CH 材料、A/Z、rho、几何、激光、MGD 10 群与输出设置与 `VCH_ml_de2um` 一致。
- `submit_flash.sh` 不含 `#SBATCH -t` / `#SBATCH --time`，即不设置短 walltime。
- 极短测试作业状态为 `COMPLETED`，下载产物存在。

**上级导航**：[VCH_ml_de2um](../VCH_ml_de2um/README.md)
