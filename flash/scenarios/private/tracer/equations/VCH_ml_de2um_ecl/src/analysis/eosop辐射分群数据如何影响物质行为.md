# eosop 辐射分群数据如何影响物质行为

> 场景：`VCH_ml_de2um_ecl`（1D / 3T / MGD，10 能群，tabular `ionmix4`）
> 本文是简明版；逐行源码、单位订正、闭环推导见 [`能量方程各项的计算说明与源码对应关系.md`](能量方程各项的计算说明与源码对应关系.md) 第 2.6 节。

## 0. 数据来源：同一张 `.cn4` 表，两组块

`eosop`（IONMIX `.cn4`）同时存 EOS 量与辐射量，查表坐标都是 \((n_{\rm ion},T_e)\)，其中 \(n_{\rm ion}=\texttt{sumy}\,\rho\,N_A=\rho/\bar A\,N_A\)。

| 块 | 内容 | 用途 |
|---|---|---|
| 16 | 能群边界 \(E_g\)，共 \(N_g+1\) 个 | 定义群区间；Planck 带份额 |
| 17 | Rosseland 群不透明度 \(\kappa_{{\rm R},g}\) | 扩散系数 \(D_g\) |
| 18 | Planck 吸收群不透明度 \(\kappa_{{\rm A},g}\) | 吸收源 `ABSR` |
| 19 | Planck 发射群不透明度 \(\kappa_{{\rm E},g}\) | 发射源 `EMIS` |

三类不透明度查表统一使用电子温度 `TELE_VAR`（`Opacity.F90:110-111`），再乘 \(\rho\) 转为 cm\(^{-1}\)。

这两组数据通过**两条路径**影响物质行为：辐射压（力学路径）和内能—温度—压力（热学路径）。

---

## 1. 路径一：辐射压（直接进入总压，推动物质）

辐射压由辐射能量密度给出：

\[
u_r=\sum_{g=1}^{10}u_g=\rho\,erad,\qquad
p_r=\frac{a_rT_r^4}{3}=\frac{u_r}{3}.
\]

它进入总压并直接产生加速度：

\[
P_{\rm tot}=p_e+p_i+p_r,
\]

\[
\frac{\partial(\rho v_x)}{\partial t}
+\frac{\partial(\rho v_x^2+P_{\rm tot})}{\partial x}=0
\quad\Rightarrow\quad
a_x=-\frac{1}{\rho}\frac{\partial P_{\rm tot}}{\partial x}.
\]

eosop 在这条路径中的作用：\(\kappa_{{\rm R},g}\) 决定 \(D_g=c/(3\kappa_{{\rm R},g}\rho)\)，经限流后给出 \(q_g=-D_g\nabla u_g\)，从而决定 \(u_g\) 的空间分布——**辐射压的梯度由此被塑造**。群边界 \(E_g\) 决定每个群的能量区间。

特点：**不需要反解 \(T_e\)**，\(p_r\) 是辐射场的力学表现；\(p\,dV\) 功与物质做可逆交换：\(u_r^{\rm new}=u_r^{\rm adv}-\Delta t\,p_r\nabla\!\cdot\!\mathbf v\)（`hy_uhd_multiTempAfter.F90:234`）。

链条：

\[
\boxed{
\kappa_{{\rm R},g}^{\rm eosop}
\Rightarrow D_g \Rightarrow q_g \Rightarrow u_g \Rightarrow u_r
\Rightarrow p_r=\frac{u_r}{3}
\Rightarrow P_{\rm tot}
\Rightarrow a_x=-\frac{\nabla P_{\rm tot}}{\rho}
}
\]

---

## 2. 路径二：辐射能流 → 内能 → 温度 → 压力（间接推动物质）

这条路径分五步，eosop 数据从发射/吸收两端进入。

**（1）扩散重分布**

\[
\kappa_{{\rm R},g}\xrightarrow{\times\rho}\kappa_{{\rm tr},g}
\Rightarrow D_g=\frac{c}{3\kappa_{{\rm tr},g}}
\xrightarrow{\text{限流}}D_g^{\rm lim}
\Rightarrow q_g=-D_g^{\rm lim}\nabla u_g .
\]

扩散只在 cell 之间搬能，不是源。

**（2）发射与吸收：辐射能与电子内能的双向交换**

\[
Q_{{\rm emis},g}
=
\kappa_{{\rm E},g}\,c\,a\,T_e^4\,
\frac{15}{\pi^4}
\left[
P\!\left(\frac{E_{g+1}}{k_BT_e}\right)
-
P\!\left(\frac{E_g}{k_BT_e}\right)
\right]
\quad(\text{电子失能，辐射得能}),
\]

\[
\texttt{ABSR}_g=c\,\kappa_{{\rm A},g}\rho\quad[\mathrm{s^{-1}}],
\qquad
Q_{{\rm abs},g}=\texttt{ABSR}_g\,u_g
\quad(\text{辐射失能，电子得能}).
\]

群边界 \(E_g\) 决定 Planck 谱中落入该群的份额；发射用 \(T_e\) 体现 non-LTE。

**（3）净交换写入电子内能**

源码用 `MGDC_VAR` 累加净交换（`RadTrans.F90:337-339,540-542`），步末直接改写 `EELE_VAR`（`:589`）：

\[
\texttt{MGDC}=\sum_g\left(Q_{{\rm abs},g}-Q_{{\rm emis},g}\right),
\qquad
e_e^{\rm new}=e_e^{\rm old}+\frac{\Delta t}{\rho}\,\texttt{MGDC}.
\]

**（4）EOS 反解 \(T_e\)，查表得 \(p_e\)**

`eele` 是**反解目标**而非查表坐标；表坐标仍是 \((n_{\rm ion},T_e)\)（`Eos.F90:1567-1744`）：

\[
e_e \xrightarrow[\text{旧 }T_e\text{ 作初值}]{\text{Newton 迭代}}
T_e^{\rm new}
\;\text{使}\;
e_{\rm ele}^{\rm table}(n_{\rm ion},T_e^{\rm new})=e_e,
\]

\[
p_e=P_{\rm ele}^{\rm table}(n_{\rm ion},T_e^{\rm new})\quad(\text{查表块，非解析式}).
\]

随后 `Eos_putData.F90:266-276` 写回 `TELE_VAR/PELE_VAR/PRES_VAR`。

**（5）总压梯度推动物质**

\[
P_{\rm tot}=p_i+p_e+p_r
\Rightarrow
F_{x,\rm mom}=\rho v_x^2+P_{\rm tot}
\Rightarrow
a_x=-\frac{1}{\rho}\frac{\partial P_{\rm tot}}{\partial x}.
\]

完整链条：

\[
\boxed{
(\kappa_{{\rm E},g},\kappa_{{\rm A},g},E_g)^{\rm eosop}
\Rightarrow Q_{\rm emis},Q_{\rm abs}
\Rightarrow \Delta e_e\ (\texttt{EELE})
\xrightarrow{\text{反解 }T_e}
\Delta p_e
\Rightarrow \Delta P_{\rm tot}
\Rightarrow a_x
}
\]

---

## 3. 两条路径的对比

| | 路径一：辐射压 | 路径二：内能—温度—压力 |
|---|---|---|
| 主要 eosop 数据 | \(\kappa_{{\rm R},g}\)（块 17）+ 群边界 | \(\kappa_{{\rm E},g}\)（19）、\(\kappa_{{\rm A},g}\)（18）+ 群边界 |
| 中间量 | \(u_g \to u_r \to p_r\) | \(Q_{\rm emis},Q_{\rm abs} \to e_e \to T_e \to p_e\) |
| 是否反解 \(T_e\) | 否 | 是（Newton + 二分兜底） |
| 是否需查 EOS 块 | 否（\(p_r=u_r/3\) 解析） | 是（\(P_{\rm ele}(n_{\rm ion},T_e)\) 查表） |
| 对总能量 | 可逆功 \(p\,dV\)，不产生净源 | `emis/absr` 净交换，总量中相互抵消 |
| 作用速度 | 即时（同一子步内的压强项） | 跨步延迟一拍（见下） |

**时序**：Driver 顺序 `Hydro → RadTrans → Diffuse → sourceTerms`（`Driver_evolveFlash.F90` 原始模板行号 `:293,305,306,317`；本地插桩件对应 `:478,492,495,508`，完整链含 `Circuit`，见主文档 0.2.4 节）。本步 RadTrans 写入的 \(e_e,p_e\) 供**下一步** Hydro 使用；本步动量方程用的是上一步留下的压强。因此路径二在离散时间上滞后一步。

---

## 4. chk 中可对照的变量

| 物理量 | chk 变量 |
|---|---|
| 群辐射比能 | `r001..r010`，与 `erad` 一致性达机器精度 |
| 群扩散通量 | `q01..q10`（`COND_VAR` 与 per-volume \(u_g\) 构造） |
| 群净源 | `s01..s10 = (EMIS - ABSR·u_g)Δt` |
| 辐射压 | `prad`；总压 `pres` |
| 电子内能 / 温度 / 压强 | `eele` / `tele` / `pele` |
| 辐射累计贡献 | `cra`（RadTrans）、`crr`（辐射分量） |
| 电子分量累计 | `ceu` |

注：`fxr` 当前由 `mgdc` 构造，是**诊断占位**，不是定量辐射通量；定量通量用 `q01..q10`。

---

## 5. 理想气体近似下的完整方程组

> **替代范围**：只把 EOS 部分（\(e_e\to T_e\to p_e\)）从 `.cn4` 查表换成理想气体解析式；**辐射不透明度 \(\kappa_{{\rm E},g},\kappa_{{\rm A},g},\kappa_{{\rm R},g}\) 和群边界 \(E_g\) 仍来自 eosop**，否则链条失去物理输入。这样处理后，图中的“反解 \(T_e\)”变成一步解析换算。

### 5.1 记号

| 符号 | 含义 |
|---|---|
| \(\rho,\ v_x\) | 密度、速度 |
| \(e_e,e_i,e_r\) | 电子/离子/辐射比能（erg/g） |
| \(u_g=\rho r_g\) | 第 \(g\) 群辐射体能量密度（erg/cm³） |
| \(p_e,p_i,p_r\) | 电子/离子/辐射压 |
| \(\gamma_e,\gamma_i\) | 电子/离子绝热指数 |
| \(n_i=\texttt{sumy}\,\rho N_A=\rho/\bar A\,N_A\) | 离子数密度 |
| \(n_e=Z\,n_i\) | 电子数密度（\(Z\) 为平均电离度） |
| \(a,c,k_B\) | 辐射常数、光速、玻尔兹曼常数 |

### 5.2 辐射方程组（MGD，\(g=1..10\)）

群能量方程（体能量密度）：

\[
\frac{\partial u_g}{\partial t}
+\frac{\partial (u_g v_x)}{\partial x}
=
-\frac{\partial q_g}{\partial x}
+Q_{{\rm emis},g}
-Q_{{\rm abs},g}.
\]

扩散通量（eosop 块 17）：

\[
\kappa_{{\rm tr},g}=\rho\,\kappa_{{\rm R},g},\qquad
D_g=\frac{c}{3\kappa_{{\rm tr},g}},
\qquad
q_g=-D_g\,\frac{\partial u_g}{\partial x}.
\]

吸收（eosop 块 18）：

\[
\texttt{ABSR}_g=c\,\kappa_{{\rm A},g}\rho\quad[\mathrm{s^{-1}}],
\qquad
Q_{{\rm abs},g}=\texttt{ABSR}_g\,u_g=c\,\rho\kappa_{{\rm A},g}u_g .
\]

发射（eosop 块 19 + 块 16 群边界）：

\[
Q_{{\rm emis},g}
=
\rho\kappa_{{\rm E},g}\,c\,a\,T_e^4\,
\frac{15}{\pi^4}
\left[
P\!\left(\frac{E_{g+1}}{k_BT_e}\right)
-
P\!\left(\frac{E_g}{k_BT_e}\right)
\right],
\]

\[
P(x)=\int_x^\infty \frac{y^3}{e^y-1}\,dy,\qquad P(0)=\frac{\pi^4}{15}.
\]

全群求和与辐射压：

\[
u_r=\sum_{g=1}^{10}u_g,\qquad
p_r=\frac{a_rT_r^4}{3}=\frac{u_r}{3}.
\]

### 5.3 辐射—物质净交换

\[
\texttt{MGDC}
=
\sum_{g=1}^{10}\left(Q_{{\rm abs},g}-Q_{{\rm emis},g}\right),
\]

\[
e_e^{\rm new}
=
e_e^{\rm old}
+
\frac{\Delta t}{\rho}\,\texttt{MGDC}.
\]

辐射方程中同一项以相反符号出现：\(+Q_{\rm emis}-Q_{\rm abs}\)，故两者对总能量抵消。

### 5.4 理想气体 EOS（替代查表）

电子：

\[
p_e=(\gamma_e-1)\,\rho\,e_e,
\qquad
e_e=c_{v,e}\,T_e,
\qquad
c_{v,e}=\frac{n_e k_B}{\rho(\gamma_e-1)}
=\frac{Z\,\texttt{sumy}\,N_A k_B}{\gamma_e-1},
\]

\[
T_e=\frac{(\gamma_e-1)\,e_e}{Z\,\texttt{sumy}\,N_A k_B}.
\]

离子：

\[
p_i=(\gamma_i-1)\,\rho\,e_i,
\qquad
T_i=\frac{(\gamma_i-1)\,e_i}{\texttt{sumy}\,N_A k_B}.
\]

辐射：

\[
p_r=\frac{u_r}{3}=\frac{\rho e_r}{3}.
\]

总压：

\[
P_{\rm tot}
=
p_e+p_i+p_r
=
\rho\left[(\gamma_e-1)e_e+(\gamma_i-1)e_i+\frac{e_r}{3}\right].
\]

### 5.5 物质能量方程

电子（含辐射净交换、导热、激光、电子-离子交换）：

\[
\frac{\partial(\rho e_e)}{\partial t}
+\frac{\partial(\rho v_x e_e)}{\partial x}
=
-p_e\frac{\partial v_x}{\partial x}
-\frac{\partial q_e}{\partial x}
+Q_{\rm las}
+Q_{ei}
+\left(-Q_{\rm emis}+Q_{\rm abs}\right),
\qquad
q_e=-\kappa_e\frac{\partial T_e}{\partial x}.
\]

离子：

\[
\frac{\partial(\rho e_i)}{\partial t}
+\frac{\partial(\rho v_x e_i)}{\partial x}
=
-p_i\frac{\partial v_x}{\partial x}
+Q_{ie}.
\]

总能量（\(U=\rho(e_e+e_i+e_r)+\tfrac12\rho v_x^2\)）：

\[
\frac{\partial U}{\partial t}
+\frac{\partial\left[(U+P_{\rm tot})v_x\right]}{\partial x}
=
Q_{\rm las}-\frac{\partial q_e}{\partial x}.
\]

辐射净交换与导热在总量中相互抵消，不是外源。

### 5.6 动量方程

守恒形式：

\[
\frac{\partial(\rho v_x)}{\partial t}
+
\frac{\partial\left(\rho v_x^2+P_{\rm tot}\right)}{\partial x}
=0.
\]

面通量与加速度：

\[
F_{x,\rm mom}=\rho v_x^2+P_{\rm tot},
\qquad
a_x=-\frac{1}{\rho}\frac{\partial P_{\rm tot}}{\partial x}.
\]

### 5.7 链条的显式闭式表达（理想气体版）

由 5.3 与 5.4 直接代入，无需迭代：

\[
\Delta p_e
=
(\gamma_e-1)\rho\,\Delta e_e
=
(\gamma_e-1)\,\texttt{MGDC}\,\Delta t,
\]

\[
\Delta T_e
=
\frac{(\gamma_e-1)\,\Delta e_e}{Z\,\texttt{sumy}\,N_A k_B}
=
\frac{(\gamma_e-1)\,\texttt{MGDC}\,\Delta t}
{\rho\,Z\,\texttt{sumy}\,N_A k_B},
\]

若只保留电子路径（\(p_i,p_r\) 不变），

\[
\Delta P_{\rm tot}=\Delta p_e=(\gamma_e-1)\,\texttt{MGDC}\,\Delta t,
\]

\[
\Delta a_x
=
-\frac{1}{\rho}\frac{\partial \Delta P_{\rm tot}}{\partial x}
=
-\frac{(\gamma_e-1)\Delta t}{\rho}\,
\frac{\partial\,\texttt{MGDC}}{\partial x}.
\]

因此图中链条在理想气体下写为：

\[
\boxed{
(\kappa_{{\rm E},g},\kappa_{{\rm A},g},E_g)^{\rm eosop}
\Rightarrow
Q_{\rm emis},Q_{\rm abs}
\Rightarrow
\texttt{MGDC}\Rightarrow\Delta e_e
\xrightarrow[\text{解析，无迭代}]{T_e=(\gamma_e-1)e_e/(Z\,\texttt{sumy}N_Ak_B)}
\Delta p_e
\Rightarrow
\Delta P_{\rm tot}
\Rightarrow
a_x
}
\]

### 5.8 与查表版的差别

| 环节 | 查表版（本场景实际） | 理想气体版 |
|---|---|---|
| \(e_e\to T_e\) | Newton 迭代反解，旧 \(T_e\) 作初值，二分兜底 | 直接代入 \(T_e=(\gamma_e-1)e_e/(Z\,\texttt{sumy}N_Ak_B)\) |
| \(T_e\to p_e\) | 查 \(P_{\rm ele}(n_{\rm ion},T_e)\) 块 | \(p_e=(\gamma_e-1)\rho e_e\) |
| 不透明度 \(\kappa\) | 查 eosop 块 17/18/19 | **仍查 eosop 块 17/18/19**（不变） |
| 群边界 \(E_g\) | eosop 块 16 | **仍用 eosop 块 16**（不变） |
| 压强链 | \(\Delta p_e\Rightarrow\Delta P_{\rm tot}\Rightarrow a_x\) | 同左 |

理想气体版把 EOS 环节的迭代与查表替换为两个解析式，其余方程（辐射多群方程、发射/吸收源、总压、动量方程）完全一致；因此它适合做机制分析与量级估算，但不适合替代本场景的定量结果。

### 5.9 离子温度、离子压、辐射温度、辐射压如何更新

既然 \(T_e\) 由 \(e_e\) 经理想气体公式求得，其余三个温度/压强也各自有对应的“内能 → 温度/压强”关系。关键是：**这三个量都不是独立演化的，而是由各自的内能（\(e_i\)、\(e_r\)）按状态关系导出**；真正被方程更新的只有内能 \(e_i\)、\(e_r\)。

#### 5.9.1 离子：\(T_i\)、\(p_i\) 由离子内能 \(e_i\) 导出

理想气体关系（与电子同形式，只是电离度 \(Z\to1\)）：

\[
p_i=(\gamma_i-1)\,\rho\,e_i,
\qquad
T_i=\frac{(\gamma_i-1)\,e_i}{\texttt{sumy}\,N_A k_B},
\]

对应增量：

\[
\Delta p_i=(\gamma_i-1)\,\rho\,\Delta e_i,
\qquad
\Delta T_i=\frac{(\gamma_i-1)\,\Delta e_i}{\texttt{sumy}\,N_A k_B}.
\]

\(e_i\) 本身由两条路径更新：

**（a）离子能量方程**（5.5 节第二式）：平流 + 压强功 + 电子-离子交换 \(Q_{ie}\)：

\[
\frac{\partial e_i}{\partial t}
+\mathbf v\cdot\nabla e_i
=
-\frac{p_i}{\rho}\nabla\!\cdot\!\mathbf v
+\frac{Q_{ie}}{\rho}.
\]

**（b）EOS 总内能余量闭合**：`hy_uhd_multiTempAfter.F90:235` 令

\[
e_i^{\rm new}=\frac{u_{\rm tot}-u_e^{\rm new}-u_r^{\rm new}}{\rho},
\qquad
u_{\rm tot}=\rho\,e_{\rm int}.
\]

理想气体下 \(e_{\rm int}=e_e+e_i+e_r\)，所以该式保证三份内能之和与 EOS 总内能一致。电子内能 \(e_e\) 的任何变化（包括 5.3 节的辐射净交换 \(\texttt{MGDC}\Delta t/\rho\)）都会通过这条余量式**反向改变 \(e_i\)**，从而改变 \(p_i,T_i\)。

**（c）电子-离子交换**：`Heatexchange`（Spitzer 版 `Heatexchange.F90:190-212`）按热容比重新分配 \(T_e,T_i\)，保证 \(\Delta u_e+\Delta u_i=0\)：

\[
c_{v,e}(T_e^{\rm new}-T_e)
=
-c_{v,i}(T_i^{\rm new}-T_i),
\qquad
c_{v,i}=\frac{\texttt{sumy}\,N_A k_B}{\gamma_i-1}.
\]

然后由新的 \(T_i\) 反算 \(e_i\) 与 \(p_i\)。这条路径把辐射给电子的能量进一步传给离子。

#### 5.9.2 辐射：\(T_r\)、\(p_r\) 由辐射内能 \(e_r\) 导出

辐射的理想气体对应物是黑体辐射状态方程（\(p=u/3\)，不是粒子理想气体）：

\[
u_r=\rho\,e_r,\qquad
p_r=\frac{u_r}{3}=\frac{\rho\,e_r}{3},
\qquad
T_r=\left(\frac{u_r}{a_r}\right)^{1/4}
=\left(\frac{3p_r}{a_r}\right)^{1/4}.
\]

对应增量（对 \(u_r=a_rT_r^4\) 取微分）：

\[
\Delta p_r=\frac{\Delta u_r}{3}=\frac{\rho\,\Delta e_r}{3},
\qquad
\Delta T_r=\frac{T_r}{4}\,\frac{\Delta u_r}{u_r}.
\]

\(u_r\)（或 \(e_r=erad\)）由两条路径更新：

**（a）MGD 群能量方程求和**（5.2 节）：把 10 个群方程相加，

\[
\frac{\partial u_r}{\partial t}
+\frac{\partial(u_r v_x)}{\partial x}
=
-\frac{\partial q_r}{\partial x}
+Q_{\rm emis}-Q_{\rm abs},
\qquad
q_r=\sum_g q_g,
\]

其中 \(Q_{\rm emis}-Q_{\rm abs}=\sum_g(Q_{{\rm emis},g}-Q_{{\rm abs},g})=-\texttt{MGDC}\) 就是 5.3 节辐射侧 received 的净源（与电子侧符号相反）。

**（b）辐射压强功**：`hy_uhd_multiTempAfter.F90:234`

\[
u_r^{\rm new}=u_r^{\rm adv}-\Delta t\,p_r\,\nabla\!\cdot\!\mathbf v.
\]

物质压缩（\(\nabla\!\cdot\!\mathbf v<0\)）使 \(u_r\) 增加，膨胀使其减少。这一步与 \(p_r\) 对物质做 \(p\,dV\) 功互为能量—动量两侧的对应。

**（c）多群重标定**：RadTrans 步末 `ERAD_VAR = Σ(r_g)`（`RadTrans.F90:544-552`）；下一步开头若 `ERAD_VAR` 已被 Hydro 压强功改变，则按比例摊回各群（`RadTrans.F90:175-177`）：

\[
f=\frac{ERAD\_VAR}{\sum_g r_g},\qquad r_g\leftarrow f\,r_g .
\]

#### 5.9.3 四个量的更新来源汇总

| 量 | 状态关系（由内能导出） | 内能更新来源 |
|---|---|---|
| \(T_i\) | \((\gamma_i-1)e_i/(\texttt{sumy}N_Ak_B)\) | 离子能量方程、EOS 余量闭合、Heatexchange |
| \(p_i\) | \((\gamma_i-1)\rho e_i\) | 同上，再乘 \(\rho(\gamma_i-1)\) |
| \(T_r\) | \((u_r/a_r)^{1/4}=(\rho e_r/a_r)^{1/4}\) | MGD 群能量方程求和、\(p\,dV\) 功、多群重标定 |
| \(p_r\) | \(u_r/3=\rho e_r/3\) | 同上，再除以 3 |

关键点：**只有 \(e_i,e_r\) 是被方程更新的动力学变量**；\(T_i,p_i,T_r,p_r\) 都是内能的即时函数。这与 \(T_e,p_e\) 的地位完全相同——区别只在状态关系的形式：电子/离子用理想气体，辐射用 \(p=u/3\)。四个量随后一起进入总压

\[
P_{\rm tot}=p_e+p_i+p_r
\]

并共同决定动量方程的加速度 \(a_x=-\nabla P_{\rm tot}/\rho\)。

#### 5.9.4 疑问澄清：辐射能给电子时，离子能变不变？

**简短回答：在 RadTrans 这一步里，离子能严格不变；但在同一时间步后面的 Heatexchange 和下一步的 Hydro 里会变。**

**（1）RadTrans 步：只有电子与辐射交换，离子不参与**

源码中 `RadTrans.F90` 全文**没有任何对 `EION_VAR` 的写入**；净交换只写电子（`:589`）：

```fortran
589: blkPtr(EELE_VAR,i,j,k) = blkPtr(EELE_VAR,i,j,k) + change*dt/rho
```

辐射侧由含吸收/发射源的扩散方程解出新的群能量，再累加成 `ERAD_VAR`（`:544-552`）。发射/吸收这一对的符号关系是

\[
\Delta u_e^{\rm rad}
=
+\texttt{MGDC}\,\Delta t/\rho ,
\qquad
\Delta u_r^{\rm rad}
=
-\texttt{MGDC}\,\Delta t/\rho ,
\]

两者等大反号，**局地总量守恒**。电子得到的能量全部来自辐射，没有一分直接来自离子，所以

\[
\Delta u_i\big|_{\rm RadTrans}=0 .
\]

步末的 `Eos_wrapped(MODE_DENS_EI_GATHER)`（`:596`）以 `EION_VAR` 为输入，`Eos_putData.F90:268` 把它原值写回，只更新温度/压强/总内能，**不改变离子内能**。

**（2）同一时间步的 sourceTerms：Heatexchange 把电子能分给离子**

Driver 顺序 `Hydro → RadTrans → Diffuse → sourceTerms`（0.2.4 节；行号口径同上），RadTrans 之后紧接着 `Driver_sourceTerms.F90:64` 调用 `Heatexchange`。Spitzer 版按库仑弛豫等大反号地改两份内能（`Heatexchange.F90:211-212`）：

```fortran
211: solnData(EION_VAR,i,j,k) = solnData(EION_VAR,i,j,k) + cvion*(tion_new-tion)
212: solnData(EELE_VAR,i,j,k) = solnData(EELE_VAR,i,j,k) + cvele*(tele_new-tele)
```

满足 \(c_{v,e}\Delta T_e=-c_{v,i}\Delta T_i\)，即 \(\Delta u_e+\Delta u_i=0\)。如果辐射刚加热了电子使 \(T_e>T_i\)，这里就把一部分电子能转给离子：\(\Delta u_i>0,\ \Delta u_e<0\)。**这才是在同一个时间步内离子能第一次被改变。**

**（3）下一步的 Hydro：余量闭合与 \(p\,dV\) 功**

下一循环进入 Hydro 时，`hy_uhd_multiTempAfter.F90:233-235`：

```fortran
233: uele_new = uele_adv - dt * pele * divv
234: urad_new = urad_adv - dt * prad * divv
235: uion_new = utot_new - uele_new - urad_new
```

离子内能取 EOS 总内能减去电子、辐射后的余量。这一步包含两层含义：

\[
u_i^{\rm new}=u_{\rm tot}-u_e^{\rm new}-u_r^{\rm new}.
\]

若 \(u_{\rm tot}\) 不变而电子/辐射因 \(p\,dV\) 功增减，离子就吸收相反的变化；此外 EOS 总内能本身由平流与总压功更新。因此离子能在这里通过**余量机制**再次改变，并吸收电子/辐射压强功的对偶部分。

**（4）三步时序小结**

\[
\boxed{
\underbrace{\text{RadTrans}:\ \Delta u_e=-\Delta u_r,\ \Delta u_i=0}_{\text{辐射能只进电子}}
\;\Rightarrow\;
\underbrace{\text{Heatexchange}:\ \Delta u_e+\Delta u_i=0}_{\text{同一步内电子}\to\text{离子}}
\;\Rightarrow\;
\underbrace{\text{下一步 Hydro}:\ u_i=u_{\rm tot}-u_e-u_r}_{\text{余量闭合与 }p\,dV}
}
\]

所以“辐射能转化到电子能时离子不变”只在 RadTrans 子步内成立；从完整时间步看，离子能会被 Heatexchange 和 Hydro 余量闭合两次改写到新的平衡值。
