# FLASH 源码核查与新增物理量：七阶段 gate 清单

> 本文件是 `flash-source-var-audit` 的详细流程参考。脚本只在仓库原位调用，不复制到 skill。

## 阶段 1：源码核查

**输入**：目标方程/物理量名、FLASH 4.8 源码树、场景本地 F90 覆盖件。

**操作**：
1. 用 `flash-knowledge/references/src_finding/` 的方程↔源码映射定位实现文件与子程序。
2. 同时记录原始模板行号（`.orig` / WSL 原始源）与本地插桩件行号，禁止混用。
3. 记录 Driver 实际调用链，含 `Simulation_adjustEvolution`、`Circuit`、`Hydro`、`RadTrans`、`Diffuse`、`Driver_sourceTerms`；宏分支（如 `DRIVER_DIFFULAST`）单独标注是否编译。
4. 核对单位与口径：
   - 比能 erg/g，体能量密度 erg/cm³；体量 = ρ × 比能。
   - `absr` 是吸收率系数 s⁻¹，体积吸收源为 `absr·u_g`。
   - `emis` 是群积分发射体源 erg·cm⁻³·s⁻¹。
   - `mgdc` 是 MGD 临时累加器，不是限流后扩散系数；限流后 \(D_g\) 在 `COND_VAR`。
   - `Opacity()` 对 PA/PE/RO 统一用 `TELE_VAR` 查表，不用 `TRAD_VAR`。
   - 3T 分量数组顺序为 `(eele,eion,erad)`；EOS `EINT1/2/3` 为 `(eion,eele,erad)`。

**Gate**：方程、源码文件、调用点、单位四项都有证据；原始/本地行号已分开记录。

**失败处理**：源码与文档冲突时以 FLASH 4.8 源码为准，并把冲突列入文档同步清单。

---

## 阶段 2：变量设计

**输入**：需输出的中间量/新物理量清单、已有内置变量清单。

**操作**：
1. 建立 EXPECTED_VARS：区分内置、新增、后处理派生。
2. 所有新增 chk 变量名 ≤4 字符；检查截断后前 4 字符是否重名。
3. 先查内置变量：如 MGD 已输出 `r001..r010`，Config 不得重复声明；自定义群量用 `q01..q10` / `s01..s10`。
4. 确定变量类型：`VARIABLE NAME TYPE: PER_VOLUME` 或默认中心 unk；与源码写入类型一致。
5. 规划 `plot_var_N`：从 1 连续编号，≤12 项；第 13 项起会被静默忽略。

**Gate**：运行 `preflight_variable_audit.py` 类预检，必须无 overlong / missing / truncated-duplicate。

**失败处理**：重名或超长时改短名并重跑预检；内置变量冲突时删除 Config 声明，复用内置变量。

---

## 阶段 3：插桩实现

**输入**：Config 基座、目标 F90 覆盖件、变量清单。

**操作**：
1. 生成器生成基础 Config 后再追加 `VARIABLE`，避免重新生成时覆盖。
2. 源码一律用 `<NAME>_VAR` 宏，禁止硬编码索引。
3. 每个新变量必须在运行期被写入；只声明不写会得到全 0。
4. 能量账本采用统一诊断总能：
   \[
   U=\rho(e_e+e_i+e_r)+\tfrac12\rho v^2 .
   \]
5. 对每个算子执行前快照、调用后差分累计；同一差分同时写算子项、总量项和分量项。
6. 残余项必须在总项更新后计算，例如 `COX = CSO - CLA - CHX`。
7. 面通量按“右面通量写到左 cell”记录；数组第二至四维按 `NXB+8` 预留。
8. 快照索引用块列表位置 `b`，不用可能为负的 block ID。

**Gate**：代码审查确认 Config 声明、`<NAME>_VAR` 写入、累计顺序、数组边界四项齐全。

**失败处理**：出现 `Symbol ... has no IMPLICIT type` 时补 Config 声明；出现越界/段错误时检查索引与数组维数。

---

## 阶段 4：setup 覆盖

**输入**：本地 F90 覆盖件、setup 命令、objdir。

**操作**：
1. 运行 setup 后检查 objdir 中 `SimulationMain` 同名文件是否被替换为源码软链。
2. 若有，重新复制全部本地 F90 覆盖件，并用 md5/sha256 校验源与目标一致。
3. 确认 `Flash.h` 中每个 `<NAME>_VAR` 宏存在。
4. 新增 `VARIABLE` 后必须重新 setup + make；仅改 `plot_var` 属运行时变更，不需重编。

**Gate**：覆盖件哈希一致、`Flash.h` 宏存在、构建成功。

**失败处理**：覆盖未生效时检查覆盖件放置目录是否为 `SimulationMain/<SimName>/`，并检查 objdir 软链指向。

---

## 阶段 5：chk 审计

**输入**：chk 文件集合、EXPECTED_VARS。

**操作**：
1. 运行 `preflight_variable_audit.py` 检查 Config 侧变量。
2. 运行 `audit_instrumented_chk.py` 从 HDF5 `unknown names` 检查变量存在性，输出 `variable_audit.csv` / `audit_status.txt`。
3. `unknown names` 是 repr 定宽字符串，存在性用子串匹配或解码后 `.strip()`。
4. 读取 `real scalars` 中 `time/dt`，必要时用 `chk_probe.py` 类脚本做 dt 钳位、ρmax、质量守恒、温度单位自检。
5. 检查 cell 数、坐标或身份在相邻 chk 间一致；AMR 场景需锁定 refine。

**Gate**：变量 100% 存在；cell identity 通过；dt/time 正常；无 NaN 伪影。

**失败处理**：缺变量标 INTERIM，不继续宣布 PASS；identity 失败时锁定 `lrefine_min/max/min_init` 与 `nrefs`。

---

## 阶段 6：后处理闭合

**输入**：chk 集合、闭合公式定义、残差阈值。

**操作**：
1. 运行 `analyze_driver_closure.py` 计算：
   - \(R_{\rm tot}=CTO-(CHY+CRA+CDF+CSO)\)
   - \(R_{\rm src}=CSO-(CLA+CHX+COX)\)
   - \(R_{\rm comp}=CTO-(CEU+CII+CRR)\)
2. 运行 `analyze_group_radiation.py` 汇总 \(\sum_g r_g\) 与 `erad` 的相对差。
3. 空间统计同时给 median、p95、L∞；PASS 要求 median 与 L∞ 同时达标。
4. 说明 scale 定义：总量用总量五项，源项用源项四项，分量用分量四项加 `EU0`。
5. 明确 gate 口径：三条残差常为构造恒等式；分群一致性若未进入脚本 gate，标为诊断项。

**Gate**：median < 1e-4 且 L∞ < 1e-3；分群一致性低于 1e-4；缺失变量为 INTERIM。

**失败处理**：残差非 0 时先查累计顺序；构造恒等式通过但物理量异常时，回查算子调用点清单与单位口径。

---

## 阶段 7：文档同步

**输入**：核查结论、源码证据、残差结果。

**操作**：
1. 更新场景 README、ISSUES、docs 与 skill references。
2. 同步路径、行号口径、单位、占位说明、PASS gate 限制、构造恒等式说明。
3. 区分文档范围：原始 chk 物理量文档只改单位与物理含义，不写插桩新变量名。
4. 更新 `skills/` 后运行 `scripts/sync_workbuddy_skills.py --dry-run` 与 `--check`。

**Gate**：无旧路径残留；原始 chk 文档无插桩变量名；文档与源码/脚本口径一致；sync check 通过。

**失败处理**：把未同步项列入 TODO，不以“结论已口头确认”替代文档落盘。
