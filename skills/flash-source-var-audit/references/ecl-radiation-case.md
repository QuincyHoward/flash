# ecl 辐射/能量插桩新变量核查案例

> 本文件沉淀 `VCH_ml_de2um_ecl` 场景中“新增中间物理量 + 能量闭合核查”的经验，与 `snb-case.md` 互补。脚本留在仓库原位，不复制到 skill。

## 1. 场景与变量清单

场景：`flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/`。

新增 chk 变量（全部 ≤4 字符）：
- 总量/算子：`eu0 cto cot chy cra cdf cso`
- 源项拆分：`cla chx cox`
- 分量：`ceu cii crr`
- 面通量：`fxm fxe fxr`
- 自定义群通量：`q01..q10`
- 自定义群源项：`s01..s10`

MGD 内置群能量：`r001..r010`，由 MGD 自动输出，Config 不得重复声明，否则 HDF5 dataset `name already exists`。

配置见 `VCH_ml_de2um_ecl.py` 生成 Config 后追加变量段；EXPECTED_VARS 见 `src/analysis/energy_equation_validation/closure_config.py`。

## 2. 插桩模式

核心文件：
- `flash_input_templates/Driver_evolveFlash.F90`
- `flash_input_templates/Driver_sourceTerms.F90`
- `flash_input_templates/RadTrans.F90`

诊断总能：

\[
U=\rho(e_e+e_i+e_r)+\tfrac12\rho v^2 .
\]

调用前 `ecl_snapshot` 记录 \(U,u_e,u_i,u_r\)，调用后 `ecl_accumulate` 用同一差分写：
- 算子项 `chy/cra/cdf/cso`；
- 总量 `cto`；
- 分量 `ceu/cii/crr`；
- 残差 `cot`。

动能归入 `cii` 的诊断通道，不等同于源码 `uion_new` 的 EOS 余量定义。

## 3. 顺序与残余项

Driver 实际调用链：`Simulation_adjustEvolution → Circuit → Hydro → RadTrans → Diffuse → Driver_sourceTerms`。`DRIVER_DIFFULAST` 分支未编译，第二次 RadTrans/Diffuse 不执行。

`COX` 必须在 `CSO` 累计之后计算：

\[
COX = CSO - CLA - CHX .
\]

历史 bug：在 `Driver_sourceTerms.F90` 内过早计算导致 `cso-(cla+chx+cox)=1`；修复是在 Driver 的 `ecl_accumulate(CSO_VAR)` 后调用 `ecl_finalize_source()`。

## 4. AMR 与数组边界

- 快照数组按块列表位置 `b` 索引，不用可能为负的 block ID。
- 数组第二至四维扩为 `NXB+8/NYB+8/NZB+8`，避免内格索引越界导致 Hydro 段错误/malloc invalid size。
- 逐 cell 闭合要求 cell identity 稳定：锁定 `lrefine_min=lrefine_max=lrefine_min_init=9`、`nrefs=2000000000`。

## 5. 分群物理量口径

- MGD 求解循环内 `gvar` 已乘 ρ，为 per-volume 体能量密度；扩散结束才除回 per-mass。
- `rNN` 是 per-mass 比能，chk 中 \(\sum_g r_g \approx erad\)。
- 逐群通量：
  \[
  q_{NN}=-\frac{COND_{g,i}+COND_{g,i+1}}{2}\frac{u_{g,i+1}-u_{g,i}}{\Delta x}.
  \]
- 逐群源项：
  \[
  s_{NN}=(EMIS_g-ABSR_g\,u_g)\Delta t .
  \]
- `ABSR_VAR = C*absorb_opac` 是 s⁻¹；`EMIS_VAR` 是 erg·cm⁻³·s⁻¹。
- `MGDC_VAR` 是临时累加器/净交换累加器，不是扩散系数；限流后 \(D_g\) 在 `COND_VAR`。
- `fxr` 当前由 `mgdc` 构造，仅为诊断占位；定量辐射通量用 `q01..q10`。

## 6. 可执行 gate

脚本目录：`flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/src/analysis/energy_equation_validation/`。

- `preflight_variable_audit.py`：≤4 字符、缺失、4 字符截断 dup。
- `audit_instrumented_chk.py`：从 `unknown names` 审计 46/46 变量存在性。
- `analyze_driver_closure.py`：逐 cell 计算三类残差与分群一致性。
- `analyze_group_radiation.py`：输出 `group_radiation_summary.txt`。
- `plot_driver_closure.py`：生成残差与分群证据图。

PASS 判据：median < 1e-4 且 L∞ < 1e-3；identity 必须稳定；分群相对差 < 1e-4。

## 7. 闭合残差口径

三条残差：

\[
R_{\rm tot}=CTO-(CHY+CRA+CDF+CSO),
\]

\[
R_{\rm src}=CSO-(CLA+CHX+COX),
\]

\[
R_{\rm comp}=CTO-(CEU+CII+CRR).
\]

它们由插桩同一组差分构造，属于算术自洽检查。PASS 证明“已包裹算子贡献之和等于累计总量”，不能单独证明没有漏包裹改变 \(U\) 的算子；算子完整性需回查 Driver 调用点清单。

分群一致性 \(\sum_g r_g\) vs `erad` 只写入 `group_closure.csv`，未进入 `analyze_driver_closure.py` 的 PASS gate；作为附加诊断判据报告。

## 8. 源码核查要点

- 区分 WSL 原始模板 `.orig` 行号与本地插桩件行号。
- 3T 分量数组顺序为 `(eele,eion,erad)`；EOS `EINT1/2/3` 为 `(eion,eele,erad)`。
- `Opacity()` 对 PA/PE/RO 统一用 `TELE_VAR` 查表；Planck 群边界也用 `TELE_VAR`。
- `fxm=(U+P)vx`、`fxe=-κ_face ΔTe/Δx` 成立；`fxr` 仅占位。
- 本地 F90 覆盖件 setup 后会被软链覆盖，需重拷 + md5 校验。

## 9. 文档同步约束

- 场景 README、ISSUES、两篇分析主文档可写插桩新变量。
- `flash/output_pro/FLASH物理量说明.md` 与 `skills/flash-knowledge/references/src_finding/source_mapping.md` 是原始 chk 物理量文档，不写插桩新变量名；只允许用其关系解释单位/物理含义。
- 同步时修正旧路径、行号口径、单位、占位说明、PASS gate 限制与构造恒等式说明。
