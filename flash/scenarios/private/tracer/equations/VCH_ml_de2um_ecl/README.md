# VCH_ml_de2um_ecl

> 最后核对：2026-12-04 · commit 5970a5c

独立能量方程闭合验证场景。物理设置从 `flash/scenarios/private/tracer/VCH_ml_de2um` 派生，但拥有独立入口、输入目录、输出目录、分析目录，不修改原场景。

## 核心目标

在 FLASH 物理算子调用前后直接导出逐格能量变化，不依赖普通 cell-centered chk 反推能流或源项。所有新增 chk 变量名必须 ≤4 字符。

## 直接导出变量

- 总量/算子：`eu0 cto cot chy cra cdf cso`
- 源项拆分：`cla chx cox`
- 分量：`ceu cii crr`
- 面通量：`fxm fxe fxr`（`fxr` 当前由 `MGDC_VAR` 构造，仅为诊断占位；定量辐射通量用 `q01`–`q10`）
- 分群能量：`r001`–`r010`
- 分群通量：`q01`–`q10`
- 分群源项：`s01`–`s10`

## 重要约束

- 本地 F90 覆盖副本放在 `flash_input/`，通过 `SimulationMain/<SimName>` 同名覆盖机制生效。
- 不修改 WSL 原生 FLASH physics 源码。
- 本地短测与 HPC 0.4 ns 短测均已完成；结论与问题闭环见 [`ISSUES.md`](ISSUES.md)。

## 核查结论
- 直接导出量层面的总量、源项拆分与分量闭合均 PASS；三条残差是算术自洽检查。
- 41 帧 cell 身份一致，46/46 变量存在；`sum(r001..r010)` 与 `erad` 相对差最大约 3.28e-16。
- 分群一致性仅写入 `group_closure.csv`，未进入脚本 PASS gate；见分析文档 §6。

## 相关文档
- [`能量方程各项的计算说明与源码对应关系.md`](src/analysis/能量方程各项的计算说明与源码对应关系.md)
- [`eosop辐射分群数据如何影响物质行为.md`](src/analysis/eosop辐射分群数据如何影响物质行为.md)
