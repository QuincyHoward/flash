---
name: flash-source-var-audit
description: FLASH 源码核查与新增/中间物理量审计：从源码定位、变量设计、插桩实现、setup 覆盖、chk 变量审计、后处理闭合验证到文档同步。触发词：源码核查、方程源码对照、新增 VARIABLE、输出中间物理量、诊断变量、chk unknown names、4 字符截断、plot_var 白名单、闭合残差、分群一致性、SNB 新变量、ecl 插桩、物理量单位核对。
---

> 最后核对：2026-12-04 · commit 53e58a1

# FLASH 源码核查与新增物理量审计

## 适用场景

- 需要为 FLASH 场景新增 chk/plt 诊断变量、中间物理量或替代表达式物理量时。
- 需要核对方程↔源码实现、单位口径、Driver 调用顺序或本地覆盖件与原始源码差异时。
- 需要审计 HDF5 `unknown names`、4 字符截断/重名、`plot_var` 白名单或闭合残差时。
- 需要把 SNB 覆盖件工程经验与 ecl 辐射能量插桩经验合并复用时。

源码物理语义用 `flash-knowledge`；官方 runtime 参数定义用 `flash-param-lookup`；报错诊断用 `flash-pitfalls`。本 skill 负责“源码核查 → 新变量输出 → 审计闭环”的流程编排。

## 前置条件

- 确认 FLASH 4.8 WSL 源码树只读路径与场景本地覆盖件路径；路径用占位符 `<FLASH_SRC>` / `<SCENE_DIR>`。
- 确认目标场景的 `Config`、生成脚本、F90 覆盖件、`.par`、chk 输出目录与后处理脚本位置。
- 确认 Python 依赖 `h5py`、`numpy`、`matplotlib` 可用。
- 非明确要求时，不运行 FLASH 仿真、不提交 HPC 作业、不改 chk 数据。

## 七阶段流程

| 阶段 | 目标 | 必做 gate |
|---|---|---|
| 1 源码核查 | 定位方程实现与单位口径 | 区分原始模板 `.orig` 行号与本地插桩行号；用 `flash-knowledge/references/src_finding/` 做方程↔源码映射 |
| 2 变量设计 | 确定变量名、类型、是否内置 | 名称 ≤4 字符；截断后不重名；先查内置变量（如 MGD `r001..r010`）禁止重复声明 |
| 3 插桩实现 | Config 声明 + 源码写入 + 累计关系 | 一律用 `<NAME>_VAR` 宏；生成器后再追加 `VARIABLE`；残余项在总项更新后计算 |
| 4 setup 覆盖 | 让覆盖件真正进入 objdir | setup 后重拷本地 F90 覆盖件并 md5/sha256 校验；新增 `VARIABLE` 必须重新 setup + make |
| 5 chk 审计 | 确认变量落盘与物理口径 | `unknown names` 存在性；4 字符截断 dup；`time/dt`；cell identity；温度单位自检 |
| 6 后处理闭合 | 验证算子账本与分群一致性 | 逐 cell 残差、分群能量一致性、plot 白名单上限、PASS gate 口径说明 |
| 7 文档同步 | 固化结论与边界 | 更新 README/ISSUES/docs/skill references；不把插桩新变量写入原始 chk 物理量文档 |

详细判据与失败处理见 `references/workflow-checklist.md`；两类实例见 `references/snb-case.md` 与 `references/ecl-radiation-case.md`。

## 操作步骤

1. **先查源码，再定变量**
   - 用 `flash-knowledge` 的 `src_finding` 方法定位方程、Driver 调用点与源项实现。
   - 记录两套行号：WSL 原始源码/`.orig` 模板行号、本地插桩副本行号。
   - 核对单位：电子/离子/辐射比能为 erg/g，体能量密度需乘密度；`absr` 为 s⁻¹；`emis` 为 erg·cm⁻³·s⁻¹；`mgdc` 不是限流后辐射扩散系数，限流后 \(D_g\) 在 `COND_VAR`。

2. **设计变量清单**
   - 变量 ≤4 字符，建立 EXPECTED_VARS 清单并区分“内置”“新增”“后处理派生”。
   - MGD 已输出 `r001..r010` 时，Config 不再声明同名变量；自定义群通量/源项用 `q01..q10` / `s01..s10`。
   - plt 白名单 `plot_var_N` 从 1 连续编号且 ≤12 项；第 13 项起会被静默忽略。

3. **实现插桩**
   - Config 声明只开槽位；源码必须写 `solnData(<NAME>_VAR, ...)` / `solnVec(<NAME>_VAR, ...)`。
   - 对能量账本采用同一诊断总能 \(U=\rho(e_e+e_i+e_r)+\tfrac12\rho v^2\) 的调用前后快照差分。
   - 残余项在总项更新后计算，例如 `COX = CSO - CLA - CHX` 必须放在 `CSO` 累计之后。
   - 面通量按“右面通量写到左 cell”记录；快照数组用块列表位置索引，不用可能为负的 block ID；数组维数按 `NXB+8` 预留。

4. **setup 与覆盖件**
   - 以场景 Config 基座生成后追加自定义 `VARIABLE`，避免重生成覆盖。
   - setup 后重新复制 `SimulationMain` 同名 F90 覆盖件并校验哈希，防止软链回原始源码。
   - 新增 `VARIABLE` 必然改变 `Flash.h` 宏编号，必须重新 setup + make；仅改 `plot_var` 属运行时配置。

5. **chk 审计**
   - 运行 `preflight_variable_audit.py` 检查长度、缺失、4 字符截断 dup。
   - 运行 `audit_instrumented_chk.py` 从 `unknown names` 审计变量存在性，输出 CSV/status。
   - 检查 `real scalars` 中 `time/dt`，用 `chk_probe.py` 类脚本做质量守恒与温度单位自检。
   - 逐 cell 闭合必须确认 cell 数、坐标或身份在相邻 chk 间一致；AMR 场景需锁定 refine。

6. **后处理闭合**
   - 运行 `analyze_driver_closure.py` 计算总量、源项、分量残差；运行 `analyze_group_radiation.py` 汇总分群一致性。
   - PASS 判据同时检查 median 与 L∞；缺失变量记 INTERIM，不伪造结论。
   - 明确口径：三条闭合残差常是构造恒等式，PASS 仅证明算术自洽；分群一致性若未进入脚本 gate，需标为诊断项。

7. **文档同步**
   - 同步场景 README、ISSUES、docs、skill references，记录路径、单位、占位口径、PASS gate 限制。
   - 原始 chk 物理量文档只改单位与物理含义，不写入插桩新变量名；允许用新变量关系解释物理量关系。
   - 更新 Skill 后运行 `scripts/sync_workbuddy_skills.py --dry-run` 与 `--check`。

## 护栏与铁律

- 不复制脚本进 skill；脚本留在仓库原位，SKILL.md 只写调用路径与判据。
- 不用硬编码变量索引；只用 `<NAME>_VAR` 宏。
- 不在 Config 重复声明 FLASH/MGD 已内置变量。
- 不把插桩新变量写入“原始 chk 物理量”类文档。
- 不把“构造恒等式 PASS”表述为“算子完整性已证明”。
- HPC 作业不设短 walltime；按集群允许的最大/足够长 walltime，避免 TIMEOUT。
- 路径、账号、HPC 工作目录一律占位符化。

## 常见坑

| 症状 | 根因 | 处理 |
|---|---|---|
| `Symbol 'qesh_var' has no IMPLICIT type` | Config 缺 `VARIABLE` | 以 SNB Config 基座补 18 个 VARIABLE 后重新 setup |
| HDF5 `name already exists` | 重复声明或 >4 字符截断重名 | 排除内置变量；跑 4 字符截断 dup 预检 |
| 变量输出全 0 | 只声明未写入，或未进 `plot_var` | 检查源码 `<NAME>_VAR` 写入与白名单 |
| 第 13 个 `plot_var` 不出现 | 白名单上限 12 | 合并诊断或改用 chk 全量输出 |
| `cso-(cla+chx+cox)=1` | 残余项早于总项计算 | 把残余项计算移到总项累计之后 |
| Hydro 段错误 / malloc 错 | block ID 当数组索引；内格越界 | 用块列表位置索引；数组扩到 `NXB+8` |
| cell identity 失败 | AMR refine/derefine | 锁定 `lrefine_min/max/min_init` 与 `nrefs` |
| PASS 但物理量解释不通 | 构造恒等式假 PASS | 回查调用点清单与单位口径，不只看残差 |

## 关联资源

- `references/workflow-checklist.md` — 七阶段 gate 清单与失败处理。
- `references/snb-case.md` — SNB 18 变量、Config 基座、覆盖件与编译期索引。
- `references/ecl-radiation-case.md` — ecl 辐射能量插桩、分群/闭合/单位口径。
- `flash/input_gen/FLASH输出新变量的设置.md` — Config→源码→par 三段接力主文档。
- `skills/flash-scenario-setup/references/SNB_FLASH_reference.md` — SNB 工程权威参考。
- `flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/src/analysis/energy_equation_validation/` — 可执行审计脚本原位。
- `flash/output_pro/FLASH物理量说明.md` — 原始 chk 物理量口径，禁止写入插桩新变量名。
