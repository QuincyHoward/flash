# VTi_oldstyle 中 Ti 材料“辐射贡献加速度”诊断可行性分析

> 生成时间：2026-12-04 19:28:10  
> 分析对象：`flash/scenarios/private/tracer/VTi_oldstyle/`  
> 问题：在该子场景中，是否可以描述 Ti 材料的辐射贡献加速度对自身运动的影响？能否通过 `mgdc` 计算辐射贡献，或通过 `prad` 导数描述？  
> 选区口径：取 Ti 质量密度 `dens_targ` 半高范围内的物理量平均值。  
> 本文为 `draft/` 下的独立分析草稿，不修改场景脚本。

---

## 0. 结论先行

### 0.1 简短回答

**可以做诊断，但不能直接把“区域平均 `mgdc` 的时间导数”或“区域平均 `prad` 的时间导数”当作 Ti 的辐射加速度。**

正确说法是：

1. **辐射压直接路径**可以用 `prad` 的**空间梯度**构造：
   \[
   a_{r,\rm dir}=-\frac{1}{\rho}\partial_xp_r.
   \]
   注意是空间导数，不是时间导数。

2. **辐射—物质能量交换路径**可以用 `mgdc` 作为源项入口，但必须经过 EOS 把 \(\Delta e_e\) 转成 \(\Delta p_e\)，再对 \(\Delta p_e\) 取空间梯度：
   \[
   \mathrm{MGDC}\to\Delta e_e\to\Delta p_e\to\Delta P_{\rm tot}\to a_x.
   \]
   而且离散时间上滞后一步。

3. `d⟨mgdc⟩/dt` 和 `d⟨prad⟩/dt` 都不是加速度。前者是能量交换率的变化率，后者是辐射压强状态量的变化率，里面混合了平流、压缩、发射/吸收、扩散等多种效应。

4. 若坚持用 `dens_targ` 半高窗口平均，必须**先逐格计算加速度或压强梯度贡献，再在窗口内平均**。不能先平均 `mgdc` 或 `prad` 再求导。

---

## 1. VTi_oldstyle 场景现状

### 1.1 场景配置

关键脚本：

- `flash/scenarios/private/tracer/VTi_oldstyle/exact_builder.py`
- `flash/scenarios/private/tracer/VTi_oldstyle/build_vti_oldstyle.py`
- `flash/scenarios/private/tracer/VTi_oldstyle/exact_analysis.py`
- `flash/scenarios/private/tracer/VTi_oldstyle/plot_pack.py`

setup flags（`exact_builder.py:78-82`）：

```text
-1d +cartesian -nxb=16 +hdf5typeio
species=cham,targ,shld,samp
+mtmmmt +laser +uhd3t +mgd mgd_meshgroups=10
ed_maxPulseSections=300 -maxblocks=1000
```

所以：

- 1D 笛卡尔；
- 3T；
- MGD 10 群；
- 有激光；
- `targ` 是 Ti 示踪层，初始密度约 4.54 g/cm³，厚度约 0.1 µm。

`Config` 中请求：

```text
Diffuse/DiffuseMain/Unsplit
Heatexchange/HeatexchangeMain/Spitzer
Conductivity/ConductivityMain/SpitzerHighZ
```

`flash.par` 中：

```text
rt_useMGD = .true.
rt_mgdNumGroups = 10
rt_mgdFlMode = "fl_harmonic"
useHeatexchange = .true.
useConductivity = .true.
```

---

### 1.2 变量可得性

VTi_oldstyle 的 plt 白名单只有：

```text
dens, depo, tele, tion, trad, ye, sumy,
cham, targ, shld, samp, fllm
```

因此 plt 中**没有**：

- `mgdc`
- `prad`
- `pres`
- `velx`
- `erad`
- `q01..q10`
- `s01..s10`
- `dens_targ`

这些量要么从 chk 读取，要么后处理派生。

同套代码的邻近场景 chk 中确认存在：

```text
dens, velx, pres, pele, pion, prad, erad,
tele, tion, trad, ye, sumy, emis, absr, mgdc, cond, depo
```

但 VTi_oldstyle 本地目录没有下载 chk/plt 实体，正式做诊断前必须现场枚举一次 `unknown names`。

`dens_targ` 不是原生数据集，而是派生量：

\[
\boxed{
\texttt{dens\_targ}=\texttt{dens}\times\texttt{targ}
}
\]

其中 `targ` 是 Ti 质量分数。

---

### 1.3 现有分析脚本做到了什么

现有脚本已经做了：

- 用物种质量分数 `targ>0.5` 找 Ti 层边界；
- 用 \(\rho Y_{\rm Ti}\) 加权求 Ti 质心 `targ_xc`；
- 对质心时间序列求速度；
- 对 `shld` 层记录 `pres` 的 median。

但现有脚本**没有**做：

- `dens_targ` 半高/FWHM 选区；
- `mgdc` 区域平均；
- `prad` 区域平均；
- 压强梯度诊断；
- 加速度诊断；
- RadTrans 到 Hydro 的一步延迟对齐。

所以用户提出的诊断在 VTi_oldstyle 中属于新增分析，不是现成功能。

---

## 2. 为什么不能直接用 `d⟨mgdc⟩/dt`？

### 2.1 `mgdc` 的物理意义

在该 3T/MGD 体系中：

\[
\mathrm{MGDC}
=
\sum_g
\left(
Q_{{\rm abs},g}
-
Q_{{\rm emis},g}
\right).
\]

它是辐射—电子净能量交换率，单位：

\[
[\mathrm{MGDC}]
=
\mathrm{erg\,cm^{-3}\,s^{-1}}.
\]

它不是力，也不是加速度。

RadTrans 步末写入电子内能：

\[
e_e^{\rm new}
=
e_e^{\rm old}
+
\frac{\Delta t}{\rho}\mathrm{MGDC}.
\]

所以 `mgdc` 的作用是改变电子内能。只有在 EOS 把内能变成压强后，才能通过压强梯度影响动量。

---

### 2.2 正确链条

路径二的完整链条是：

\[
\mathrm{MGDC}
\Rightarrow
\Delta e_e
\Rightarrow
\Delta p_e
\Rightarrow
\Delta P_{\rm tot}
\Rightarrow
a_x.
\]

逐格写：

\[
\Delta e_e(x_i)
=
\frac{\mathrm{MGDC}(x_i)\Delta t}{\rho(x_i)},
\]

\[
\Delta p_e(x_i)
=
p_e\!\left[\rho(x_i),e_e(x_i)+\Delta e_e(x_i)\right]
-
p_e\!\left[\rho(x_i),e_e(x_i)\right],
\]

\[
a_{x,\rm ind}(x_i,t+\Delta t)
=
-\frac{1}{\rho(x_i)}
\frac{\partial\,\Delta p_e(x_i)}{\partial x}.
\]

若只做理想气体近似：

\[
\Delta p_e
\approx
(\gamma_e-1)\mathrm{MGDC}\,\Delta t,
\]

于是

\[
a_{x,\rm ind}
\approx
-\frac{(\gamma_e-1)\Delta t}{\rho}
\partial_x\mathrm{MGDC}.
\]

但 VTi_oldstyle 实际是 tabular EOS，不是理想气体；若要定量，需要逐格重算 EOS 压强差。

---

### 2.3 为什么区域平均会丢掉关键信息

加速度依赖压强梯度：

\[
a\propto\partial_xp.
\]

而区域平均满足：

\[
\langle\partial_xp\rangle\neq\partial_x\langle p\rangle.
\]

如果先对 `mgdc` 在半高窗口内平均，再对时间求导，得到的是：

\[
\frac{d}{dt}\langle\mathrm{MGDC}\rangle_W,
\]

它描述的是整个窗口净能量交换率随时间怎么变，不是 Ti 层中任意位置的加速度。

同样，`mgdc` 的空间梯度才与间接压强梯度的理想气体近似相关；`mgdc` 的时间导数没有直接的力学意义。

---

### 2.4 一步延迟

Driver 顺序是：

\[
\text{Hydro}
\to
\text{RadTrans}
\to
\text{Diffuse}
\to
\text{sourceTerms}.
\]

本步 RadTrans 的 `mgdc` 改的是本步末尾的 `EELE/PRES`，但本步 Hydro 动量已经算完；新的压强要到**下一步 Hydro**才产生加速度。

因此若用 `mgdc(t^n)` 解释 `a(t^n)`，时间对齐错了。正确对齐应近似为：

\[
\mathrm{MGDC}(t^n)
\Rightarrow
a_x(t^{n+1}).
\]

---

## 3. 为什么不能直接用 `d⟨prad⟩/dt`？

### 3.1 `prad` 是状态量，不是力

\[
p_r=\frac{u_r}{3}=\frac{a_rT_r^4}{3}.
\]

它进入总压：

\[
P_{\rm tot}=p_e+p_i+p_r.
\]

真正进入加速度的是空间梯度：

\[
\boxed{
a_{r,\rm dir}(x_i,t)
=
-\frac{1}{\rho(x_i,t)}
\frac{\partial p_r(x_i,t)}{\partial x}
}
\]

不是时间导数。

---

### 3.2 `dprad/dt` 混合了多种机制

辐射能量方程大意是：

\[
\frac{\partial u_r}{\partial t}
+
\partial_x(u_rv_x)
=
-p_r\partial_xv_x
-\partial_xq_r
+
Q_{\rm emis}-Q_{\rm abs}.
\]

因此

\[
\frac{Dp_r}{Dt}
=
\frac13\frac{Du_r}{Dt}
\]

里面同时包含：

- 压缩/膨胀 \(p\,dV\)；
- 辐射扩散通量散度；
- 发射/吸收净交换；
- 平流。

单独看 \(d\langle p_r\rangle/dt\) 不能分辨这些机制，更不能等价于加速度。

---

### 3.3 正确用法

若要描述辐射压直接推动 Ti：

\[
a_{r,\rm dir}(x_i,t)
=
-\frac{1}{\rho_i}
\frac{p_{r,i+1/2}-p_{r,i-1/2}}{\Delta x_i}.
\]

然后在 `dens_targ` 半高窗口内平均：

\[
\boxed{
\bar a_{r,\rm dir}^W(t)
=
\frac{\sum_{i\in W(t)}w_i\,a_{r,\rm dir}(x_i,t)}
{\sum_{i\in W(t)}w_i}
}
\]

其中 \(w_i\) 可以取：

- Ti 质量权重：\(w_i=\rho_{\rm Ti,i}\Delta x_i\)，更适合“Ti 材料自身”；
- 格子权重：\(w_i=\Delta x_i\)，更适合“窗口空间平均”。

必须明确写出选哪种。

---

## 4. `dens_targ` 半高窗口的正确定义

每帧先逐格计算：

\[
\rho_{\rm Ti,i}(t)
=
\texttt{dens}_i(t)\times\texttt{targ}_i(t).
\]

找 Ti 密度峰值：

\[
\rho_{\rm Ti,pk}(t)=\max_i\rho_{\rm Ti,i}(t).
\]

半高阈值：

\[
\rho_{\rm th}(t)=\frac12\rho_{\rm Ti,pk}(t).
\]

取包含峰值的连续区间：

\[
W(t)=
\left\{
i:
\rho_{\rm Ti,i}(t)\ge\rho_{\rm th}(t)
\text{ 且 } i \text{ 与峰值格连通}
\right\}.
\]

注意：

- 这不是 `targ>0.5`；
- 现有 `exact_analysis.py` 用的是质量分数阈值，不是 Ti 密度半高；
- 初始 Ti 层只有约 0.1 µm，最细 \(\Delta x\approx0.0198\) µm，约 5 格，窗口可能很窄；
- 混合后窗口会展宽并可能断裂，需要规定只取含峰值的最大连通段。

---

## 5. 推荐的诊断方案

### 5.1 方案 A：辐射压直接加速度

这是最干净、最不容易误读的方案。

逐格计算：

\[
a_{r,\rm dir,i}^n
=
-\frac{1}{\rho_i^n}
\frac{p_{r,i+1/2}^n-p_{r,i-1/2}^n}{\Delta x_i}.
\]

然后半高窗口平均：

\[
\bar a_{r,\rm dir}^{W,n}
=
\text{Average}_{i\in W^n}
\left(a_{r,\rm dir,i}^n\right).
\]

同时计算总加速度：

\[
a_{\rm tot,i}^n
=
-\frac{1}{\rho_i^n}
\frac{P_{i+1/2}^n-P_{i-1/2}^n}{\Delta x_i}.
\]

非辐射机械部分：

\[
a_{\rm nonrad,i}^n
=
a_{\rm tot,i}^n-a_{r,\rm dir,i}^n.
\]

这样可以比较：

\[
\bar a_{r,\rm dir}^{W}(t)
\quad\text{vs}\quad
\bar a_{\rm tot}^{W}(t).
\]

---

### 5.2 方案 B：mgdc 间接路径

逐格计算：

\[
\Delta e_{e,i}^n
=
\frac{\mathrm{MGDC}_i^n\Delta t^n}{\rho_i^n}.
\]

查 EOS 得：

\[
\Delta p_{e,i}^n
=
p_e(\rho_i^n,e_{e,i}^n+\Delta e_{e,i}^n)
-
p_e(\rho_i^n,e_{e,i}^n).
\]

然后一步延迟对齐：

\[
a_{r,\rm ind,i}^{n+1}
=
-\frac{1}{\rho_i^{n+1}}
\frac{\Delta p_{e,i+1/2}^n-\Delta p_{e,i-1/2}^n}{\Delta x_i}.
\]

半高窗口平均：

\[
\bar a_{r,\rm ind}^{W,n+1}
=
\text{Average}_{i\in W^{n+1}}
\left(a_{r,\rm ind,i}^{n+1}\right).
\]

若只做量级估算，可用理想气体近似：

\[
\Delta p_e\approx(\gamma_e-1)\mathrm{MGDC}\Delta t,
\]

但必须明确标注这是近似，不是 VTi_oldstyle 的实际 tabular EOS 结果。

---

### 5.3 方案 C：A/B 对照实验

若要严格证明“辐射贡献导致 Ti 自身运动改变”，最可靠的是做成对仿真：

- A：原场景，辐射开；
- B：同初始条件，关闭 MGD/辐射能量交换；
- 比较 Ti 质心速度、位置、加速度。

但要注意：

- 关闭辐射会改变初始/早期热力学状态；
- 若只改 `rt_useMGD`，EOS/opacity 仍在，差异主要来自辐射输运与交换；
- 需要保证激光、网格、材料层完全相同。

这类对照比单帧 `mgdc/prad` 相关性强得多。

---

## 6. 不推荐的做法

| 做法 | 为什么不推荐 |
|---|---|
| \(d\langle\mathrm{MGDC}\rangle_W/dt\) 当加速度 | `mgdc` 是能量交换率，不是力 |
| \(d\langle p_r\rangle_W/dt\) 当加速度 | `prad` 是状态量，时间导数混合多种机制 |
| 先平均 `prad` 再取空间梯度 | \(\langle\partial_xp\rangle\neq\partial_x\langle p\rangle\) |
| 用 `targ>0.5` 代替 `dens_targ` 半高 | 质量分数半高与质量密度半高不是一回事 |
| 直接解释 Ti 层到达左墙后的数据 | 边界污染，速度/加速度不可信 |
| 用单帧相关性强归因果 | 激光、导热、Heatexchange、\(p\,dV\) 都同时作用 |

---

## 7. 时间窗口与边界限制

`plot_pack.py` 已有说明：base 算例 Ti 层约在 1.3 ns 前接近左墙，之后数据为 boundary-limited。

因此：

\[
\boxed{
t\gtrsim1.3\ \mathrm{ns}\ \text{后的 Ti 加速度诊断应排除或明确标注}
}
\]

此外还需检查：

- 半高窗口至少包含 3–5 个格元；
- `dens_targ` 峰值不能贴近边界；
- Ti 质量分数是否已被混合稀释；
- chk 帧时间是否足够密集，能分辨一步延迟。

---

## 8. 可行的最终表述

如果你想写成论文/报告中的一句话，可以这样表述：

> 在 VTi_oldstyle 中，Ti 层的辐射直接推动可用逐格辐射压梯度 \(-(\partial_xp_r)/\rho\) 在 `dens_targ` 半高窗口内的质量加权平均来表征；辐射—物质能量交换的间接推动需用 `mgdc` 先更新电子内能并经 EOS 转为电子压强增量，再取空间梯度，且相对动量方程延迟一步。区域平均 `mgdc` 或 `prad` 的时间导数不能直接作为 Ti 材料加速度。

---

## 9. 一句话总结

\[
\boxed{
\text{可以描述，但必须“逐格算力/压强梯度 → 半高窗口平均”；不能用“窗口平均 mgdc/prad 的时间导数”。}
}
\]

- `prad`：适合做**直接辐射压加速度**，取空间梯度。
- `mgdc`：适合做**间接能量交换路径**，经 EOS 转 \(\Delta p_e\) 后取空间梯度，并延迟一步。
- `dens_targ` 半高窗口：可以作为诊断选区，但必须先逐格派生再平均。
