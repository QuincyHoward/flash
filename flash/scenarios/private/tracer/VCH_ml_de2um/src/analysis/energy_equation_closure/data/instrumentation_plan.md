# 最小插桩方案（变量名必须 ≤4 字符）

> 状态：历史方案，已被 `flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/` 插桩场景取代。本文保留原始设计记录；其中 `crd/cec/chx` 及“`chx`=未归因项”的拆分口径不同于 ecl 场景的 `CHY/CRA/CDF/CSO/CLA/CHX/COX/CEU/CII/CRR`。以下 `fxr` 与 `mgdc` 表述按源码审核结果订正。

## 判定

现有 1.6 ns 主算例 chk 虽有 30/30 审计变量，但候选评分最佳组合仍 `L2≈3.0e24`、`rel≈1`，`divF` 与 `dU/dt` 同量级且残差不小，无法证明能量方程闭合。缺失项主要是：
- 精确 Riemann 面通量；
- 与物理步同步的累计激光沉积；
- 电子导热累计项；
- 辐射扩散累计项；
- 3T 分量压强功/电子-离子交换。

## 最小插桩变量（全部 ≤4 字符）

| 名称 | 含义 | 单位 |
|---|---|---|
| `eu0` | 初始总能密度 | erg/cm³ |
| `cto` | 当前总能密度变化 | erg/cm³ |
| `cla` | 累计激光沉积 | erg/cm³ |
| `cra` | 累计辐射发射吸收净源 | erg/cm³ |
| `crd` | 累计辐射扩散散度 | erg/cm³ |
| `cec` | 累计电子导热散度 | erg/cm³ |
| `chx` | 未归因项（Hydro+交换） | erg/cm³ |
| `cot` | 闭合残差诊断 | erg/cm³ |
| `fxm` | 物质总能右面通量 | erg/cm²/s |
| `fxe` | 电子热右面通量 | erg/cm²/s |
| `fxr` | 辐射通量诊断占位 | erg/cm²/s | 若由 `mgdc` 构造则不是定量通量；定量逐群通量用 `q01`–`q10` |

变量名检查：实际 Flash.h/chk `unknown names` 中必须逐一确认无冲突；>4 字符会被 HDF5 截断，禁止使用。

## 实现路径

- 在独立场景 `VCH_ml_de2um_eflux` 的 `flash_input_eflux/Config` 中声明上述变量（PER_VOLUME）。
- 在 `Simulation_adjustEvolution.F90` 的每步钩子中，计算 3T 总能密度 `U=0.5ρu²+ρ(eele+eion+erad)`；首步初始化 `eu0`，后续更新 `cto=U-eu0`。
- 用 `depo/emis/absr/cond/mgdc/tele/prad` 的面中心近似累计 `cla/cra/cec/crd`；输出 `fxm/fxe/fxr` 作为右面通量诊断。口径订正：`absr` 是吸收率系数（s⁻¹），体积吸收源为 `absr·u_g`；`mgdc` 是 MGD 临时累加器而非限流后扩散系数，限流后 \(D_g\) 保存在 `cond`。
- 该钩子调用点在物理步之前，源项存在一个时间步对齐误差；因此短测仅用于验证编译、变量导出与数量级，严格闭合仍需 Driver 调用前后包裹（后续如果本短测仍不足则实施）。
- 短测只缩短物理时间 `tmax`，不缩短 slurm walltime。
