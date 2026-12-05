# hx_dtFactor 与激光 depo 计算详解

> 生成时间：2026-12-04 17:17:06  
> 场景：`flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/`  
> 主题：解释 `hx_dtFactor` 在 Spitzer Heatexchange 中的用法与影响；解释激光沉积量 `depo` 的计算链路。  
> 本文为 `draft/` 下的独立分析草稿，不覆盖主分析文档。

---

## 0. 两个问题

1. `hx_dtFactor=1e100` 具体怎么用？有什么影响？
2. 激光沉积量 `depo` 是怎么计算出来的？

这两个量都属于 `Driver_sourceTerms` 中的源项，但角色完全不同：

| 量 | 所属单元 | 角色 |
|---|---|---|
| `hx_dtFactor` | Heatexchange/Spitzer | 控制交换过程对时间步的限制 |
| `depo` | EnergyDeposition/Laser | 记录每步沉积到电子的比能，单位 erg/g |

---

## 1. `hx_dtFactor` 的具体用法

### 1.1 它不出现在交换公式本身

Spitzer 电子—离子交换方程是：

\[
c_{v,e}\left.\frac{dT_e}{dt}\right|_{ei}=-Q_{ei},
\qquad
c_{v,i}\left.\frac{dT_i}{dt}\right|_{ei}=+Q_{ei},
\]

\[
Q_{ei}=c_{v,e}\frac{T_e-T_i}{\tau_{ei}}.
\]

源码用解析 ODE 解更新：

\[
r=\frac{c_{v,e}}{c_{v,i}},
\]

\[
A=\frac{T_i+rT_e}{1+r},
\qquad
B=\frac{T_e-T_i}{1+r},
\]

\[
\texttt{decay}
=
\exp\left[-(1+r)\frac{\Delta t}{\tau_{ei}}\right],
\]

\[
T_e^{\rm new}=A+B\,\texttt{decay},
\qquad
T_i^{\rm new}=A-rB\,\texttt{decay}.
\]

这里没有 `hx_dtFactor`。

`hx_dtFactor` 只出现在**时间步限制器** `Heatexchange_computeDt` 中。

---

### 1.2 它限制什么？

`Heatexchange_computeDt` 计算一个允许时间步：

\[
\boxed{
\Delta t_{\rm heatXchg}
=
\texttt{hx\_dtFactor}
\cdot
\frac{e_{\rm int}}{|Q_{ei}|/\rho}
}
\]

或写成源码参考口径：

\[
\Delta t_{\rm heatXchg}
=
\texttt{hx\_dtFactor}
\cdot
\frac{e_{\rm int}\,\tau_{ei}}
{c_{v,e}|T_e-T_i|}.
\]

它表达的物理约束是：

\[
\boxed{
|\Delta u_e|_{ei}
=
|Q_{ei}|\Delta t
<
\texttt{hx\_dtFactor}\cdot u_{\rm int}
}
\]

其中

\[
u_{\rm int}=\rho e_{\rm int}.
\]

也就是说：

> 每一步通过电子—离子交换转移的能量，不要超过物质内能的某个比例。

这个比例由 `hx_dtFactor` 控制。

---

### 1.3 默认值与本场景值

| 配置 | `hx_dtFactor` | 含义 |
|---|---|---|
| FLASH 默认 | 0.5 | 每步交换能量最多约内能的 0.5 倍 |
| 本场景 | \(10^{100}\) | 实际上禁用交换时间步限制 |

本场景 `flash_input/laserslab_vchml_de2um_ecl.par` 中：

```text
useHeatexchange = .true.
hx_dtFactor = 1.000000000000000e+100
```

所以 Driver 选步时：

\[
\Delta t_{\rm heatXchg}
\sim 10^{100}\times(\text{有限量})
\]

远远大于 hydro/CFL 步，因此永远不会成为限制条件。

---

### 1.4 `hx_dtFactor=1e100` 的影响

#### 直接影响

\[
\boxed{
\text{Heatexchange 不再限制时间步}
}
\]

时间步由 Hydro CFL、扩散、辐射等其他条件决定。

本场景相关 par：

```text
cfl = 0.4
dt_diff_factor = 1e100
rt_dtFactor = 1e100
hx_dtFactor = 1e100
```

实际上辐射、扩散、热交换都不限步，主要由 Hydro CFL 决定。

---

#### 对交换精度的影响

`hx_dtFactor` 不会改变解析 ODE 解，因此不会破坏：

\[
\Delta u_e+\Delta u_i=0.
\]

但它会改变每步 \(\Delta t\)，进而改变指数衰减因子：

\[
\texttt{decay}
=
\exp\left[-(1+r)\frac{\Delta t}{\tau_{ei}}\right].
\]

如果

\[
\Delta t\gg\tau_{ei},
\]

则

\[
\texttt{decay}\approx0,
\]

电子和离子在一个步内几乎完全平衡：

\[
T_e^{\rm new}\approx T_i^{\rm new}
\approx A.
\]

这对 HEDP 场景通常是可以接受的，因为库仑弛豫时间往往远小于 hydro 步。

如果 \(\tau_{ei}\) 与 \(\Delta t\) 同量级，则禁用限制会让某些物理过程在同一时间步内变化过快，可能降低算子分裂精度，但解析解本身仍然稳定且守恒。

---

#### 对稳定性的影响

Heatexchange 使用的是解析指数解，不是显式欧拉：

\[
\texttt{decay}=e^{-(1+r)\Delta t/\tau_{ei}}\in[0,1].
\]

因此即使

\[
\Delta t\gg\tau_{ei},
\]

也不会出现显式格式那种震荡或发散。

所以 `hx_dtFactor=1e100` 在此场景下是稳定可接受的。

---

### 1.5 `hx_dtFactor` 与 `hx_ieTimeCoef` 的区别

这两个参数很容易混淆：

| 参数 | 作用位置 | 物理意义 |
|---|---|---|
| `hx_ieTimeCoef` | 乘在 \(\tau_{ei}\) 上 | 直接放慢/加快电子—离子交换速率 |
| `hx_dtFactor` | 乘在 \(\Delta t_{\rm heatXchg}\) 上 | 只控制时间步限制，不改交换公式 |

即：

\[
\tau_{ei}^{\rm used}
=
\texttt{hx\_ieTimeCoef}\,\tau_{ei},
\]

而

\[
\Delta t_{\rm heatXchg}
=
\texttt{hx\_dtFactor}\cdot
\frac{e_{\rm int}\tau_{ei}^{\rm used}}
{c_{v,e}|T_e-T_i|}.
\]

本场景只把 `hx_dtFactor` 设成 \(10^{100}\)，不改交换速率本身。

---

## 2. `depo` 是怎么计算出来的？

### 2.1 `depo` 是什么？

`depo` 对应 FLASH 的 `ed_depoVar`，是激光沉积到电子的比能：

\[
[\texttt{depo}]=\mathrm{erg/g}.
\]

在 3T 模式下，能量进入电子内能方程：

\[
\left.
\frac{\partial(\rho e_e)}{\partial t}
\right|_{\rm las}
=
Q_{\rm las}.
\]

若 `depo` 表示本时间步内沉积的比能，则：

\[
\boxed{
Q_{\rm las}
=
\rho\frac{\texttt{depo}}{\Delta t}
}
\]

单位检查：

\[
\rho\frac{\mathrm{erg/g}}{\mathrm{s}}
=
\mathrm{erg\,cm^{-3}\,s^{-1}}.
\]

---

### 2.2 总计算链路

`depo` 不是直接由经验公式一步算出，而是来自完整激光射线追踪：

\[
\boxed{
P(t)
\to
\bar P
\to
\text{ray power}
\to
\nu_{\rm ib}
\to
I=\int\nu_{\rm ib}dt
\to
P_{\rm dep}=P_{\rm ray}(1-e^{-I})
\to
\Delta E_{\rm dep}
\to
\texttt{depo}
}
\]

下面逐段说明。

---

### 2.3 第一步：脉冲功率按时间步平均

`.par` 中给出 82 段脉冲：

```text
ed_numberOfSections_1 = 82
ed_power_1_1 ... ed_power_1_82
```

`ed_computeBeamPower` 在当前 \(\Delta t\) 内对脉冲做梯形积分：

\[
\bar P
=
\frac{1}{\Delta t}
\int_t^{t+\Delta t}P(t')\,dt'.
\]

离散形式为：

\[
E_{\rm pulse}^{\Delta t}
=
\sum_{\text{segments}}
\frac{P_a+P_b}{2}(t_b-t_a),
\]

\[
\bar P=\frac{E_{\rm pulse}^{\Delta t}}{\Delta t}.
\]

---

### 2.4 第二步：光线携带功率

每条光线分配：

\[
P_{\rm ray}=\frac{\bar P}{N_{\rm rays}}.
\]

本场景 `ed_numberOfRays_1=1`，即单束单光线。

---

### 2.5 第三步：逆轫致吸收频率

光线穿过每个 cell 时，根据局部 \(T_e,n_e,Z\) 计算库仑对数：

\[
\Lambda
=
\frac{1.5}{Z e^3}
\sqrt{\frac{(k_BT_e)^3}{\pi n_e}},
\]

\[
\ln\Lambda=\max(\ln\Lambda,1.0).
\]

然后计算逆轫致碰撞频率：

\[
\boxed{
\nu_{\rm ib}
=
\frac{4}{3}
\sqrt{\frac{2\pi}{m_e}}
\frac{Z e^4}{n_c}
\frac{n_e^2}{(k_BT_e)^{3/2}}
\ln\Lambda
}
\]

其中临界密度：

\[
n_c=\frac{\epsilon_0m_e\omega^2}{e^2}
\propto \frac{1}{\lambda^2}.
\]

物理依赖：

- \(n_e\) 越高，吸收越强；
- \(T_e\) 越高，吸收越弱；
- \(\lambda\) 越短，\(n_c\) 越高，激光可进入更高密度区；
- \(Z\) 越大，逆轫致吸收越强。

---

### 2.6 第四步：光学深度与功率衰减

光线穿过 cell 的路径长度 \(\Delta s\) 对应跨越时间：

\[
\Delta t_{\rm cross}=\frac{\Delta s}{c}.
\]

简单情形下光学深度积分：

\[
I=\nu_{\rm ib}\Delta t_{\rm cross}.
\]

更精细的 1D 实现使用两点 Gauss-Legendre 求积，并考虑 \(n_e,T_e\) 沿路径的梯度。

光线剩余功率：

\[
P_{\rm ray}'=P_{\rm ray}e^{-I}.
\]

沉积到该 cell 的功率：

\[
\boxed{
P_{\rm dep}=P_{\rm ray}(1-e^{-I})
}
\]

这是光束方程

\[
\frac{dP_{\rm ray}}{ds}
=
-\kappa_{\rm ib}P_{\rm ray},
\qquad
\kappa_{\rm ib}=\frac{\nu_{\rm ib}}{c}
\]

的指数解。

---

### 2.7 第五步：沉积能量转为 `depo`

本时间步沉积能量：

\[
\Delta E_{\rm dep}=P_{\rm dep}\Delta t.
\]

若 `ed_depoVarIsPerMass=.true.`，则写入 PER_MASS 形式：

\[
\boxed{
\texttt{depo}
=
\frac{\Delta E_{\rm dep}}{\rho V}
=
\frac{P_{\rm dep}\Delta t}{m_{\rm cell}}
}
\]

其中

\[
m_{\rm cell}=\rho V.
\]

若写成 PER_VOLUME，则是：

\[
Q_{\rm las}^{\rm vol}
=
\frac{\Delta E_{\rm dep}}{V}.
\]

本场景 `depo` 采用 PER_MASS 口径，单位为 erg/g。

---

### 2.8 第六步：写入电子内能

FLASH 3T 的 `ed_updatePlasma3T` 把沉积能量写入电子通道。

若 `depo` 已归一到当前 hydro 步，则：

\[
e_e^{\rm new}
=
e_e^{\rm old}
+
\texttt{depo}.
\]

等价的体源写法为：

\[
Q_{\rm las}
=
\rho\frac{\texttt{depo}}{\Delta t}.
\]

---

### 2.9 为什么闭合核查脚本不用 `depo/Δt`？

文档中写的是：

> 在闭合核查脚本中，直接用 `EnergyDeposition` 调用前后的逐格能量差写入 `cla`，避免依赖 `depo/Δt` 的时间口径。

原因是：

1. `depo` 是 PER_MASS 变量；
2. 它的时间归一化可能与 chk 间隔或 Driver 的 \(\Delta t\) 不完全一致；
3. 直接差分更可靠：

\[
\texttt{cla}_i
=
U_i^{\rm after\,ED}
-
U_i^{\rm before\,ED}.
\]

这里

\[
U=
\rho(e_e+e_i+e_r)+\frac12\rho v_x^2.
\]

所以 `cla` 是能量账本口径的激光贡献，而 `depo` 是 EnergyDeposition 单元写入的物理沉积量。

---

## 3. 本场景相关配置

| 参数 | 值 | 作用 |
|---|---|---|
| `ed_numberOfBeams` | 1 | 单束激光 |
| `ed_numberOfRays_1` | 1 | 单光线 |
| `ed_numberOfSections_1` | 82 | 82 段脉冲 |
| `ed_crossSectionFunctionType_1` | `uniform` | 均匀截面 |
| `ed_lensX_1` | -1 cm | 透镜位置 |
| `ed_wavelength_1` | 0.351 μm | 三倍频激光 |
| `useHeatexchange` | `.true.` | 开启电子—离子交换 |
| `hx_dtFactor` | \(10^{100}\) | 禁用 HX 时间步限制 |

入口脚本中还把 82 段功率整体乘以 3，用于 0.4 ns 增强脉冲短测：

```python
ed_power_1_k *= 3.0
```

因此 `depo` 的大小不仅取决于等离子体状态，也直接取决于这组脉冲功率设置。

---

## 4. 源码与文档溯源

| 内容 | 位置 |
|---|---|
| `hx_dtFactor` 时间步公式 | `flash-sourceterms/knowledge/internals.md` §1.3 / `Heatexchange_computeDt.F90:24-44` |
| Heatexchange 解析解 | `Heatexchange.F90:190-212` |
| `useHeatexchange/hx_dtFactor` 本场景值 | `flash_input/laserslab_vchml_de2um_ecl.par:308,441` |
| sourceTerms 中调用顺序 | `flash_input_templates/Driver_sourceTerms.F90:167,173` |
| 脉冲功率平均 | `ed_computeBeamPower.F90:139-156` |
| 光线追迹主循环 | `EnergyDeposition.F90:303-319` |
| 库仑对数 | `ed_CoulombFactor.F90:54-57` |
| 逆轫致频率 | `ed_inverseBremsstrahlungRate.F90:68-70` |
| 光学深度与沉积功率 | `ed_traceBlockRays1DRec.F90:449-457` |
| `depo` 写入 | `ed_updatePlasma3T.F90` |
| 详细方程对照 | `.codebuddy/skills/flash-knowledge/references/src_finding/EnergyDeposition_方程源码对照.md` |

---

## 5. 小结

### `hx_dtFactor`

\[
\boxed{
\texttt{hx\_dtFactor} \text{ 只用于限制 Heatexchange 允许的时间步，不进入交换公式}
}
\]

本场景设为 \(10^{100}\)，所以：

- Heatexchange 不限步；
- 解析 ODE 解仍严格守恒；
- 每步电子—离子交换可能更接近完全平衡；
- 稳定性由解析解保证，不受显式步长限制；
- 时间步主要由 Hydro CFL 决定。

---

### `depo`

\[
\boxed{
\texttt{depo}
=
\frac{\text{光线在 cell 内因逆轫致吸收损失的能量}}
{\text{cell 质量}}
}
\]

核心链路：

\[
P(t)
\Rightarrow
\bar P
\Rightarrow
P_{\rm ray}
\Rightarrow
\nu_{\rm ib}
\Rightarrow
e^{-I}
\Rightarrow
P_{\rm dep}
\Rightarrow
\texttt{depo}
\Rightarrow
Q_{\rm las}.
\]

它描述的是激光通过射线追踪和逆轫致吸收实际沉积到电子的比能；闭合核查中的 `cla` 则直接用调用前后能量差记录，避免 `depo/Δt` 的时间口径风险。
