# `Simulation_initBlock.F90` 与历史模板的差异及当前特性

> 适用对象：`flash/scenarios/private/tracer/VTi_cartesian2d_one`  
> 对比对象：`flash/scenarios/private/tracer/VTi_oldstyle/ref/Simulation_initBlock.F90`  
> 当前实现由 `vti_cartesian2d_one.py` 的 `SIM_INPUT_TEXT["Simulation_initBlock.F90"]` 生成，落盘为 `sim_input/Simulation_initBlock.F90`。  
> 文档日期：2026-12-01

---

## 0. 摘要

当前 `Simulation_initBlock.F90` 与 `VTi_oldstyle` 的历史模板有本质差异：

1. 历史模板是 **1D 格心判材料**：某个 cell center 落在哪个层区间，就把整个格子设为那个材料。
2. 当前实现是 **2D Cartesian 子胞重叠体积分数初始化**：用单元在 x 方向与每个材料层的重叠长度，按质量加权同时写入密度、三温和物种质量分数。
3. 当前 x 是激光/层堆叠方向，y 是横向；材料沿 y 方向全宽铺满，不再沿用历史模板中“2D slab 只按 y 判 Ti”的写法。
4. 当前实现显式修复了 V/Ti 厚度只有 `0.1 µm` 时粗网格格心落空的问题，是初始帧 Ti 连续、V 可见的根本保证。
5. 当前实现与 `Grid_markRefineDerefine.F90` 的物种驱动细化、y 分带限级和初始播种窗口配合工作。

一句话概括：

> 历史模板回答“这个格子的中心属于哪种材料”；当前实现回答“这个格子与每种材料重叠多少质量，并按质量分数混合初始化”。

---

## 1. 背景：为什么要改 `Simulation_initBlock.F90`

### 1.1 原始 1D 场景的几何

`VTiOld2` 是 1D 精确复现算例，层结构沿 1D x 排列：

| 层 | 1D x 范围 | 厚度 | 密度 |
|---|---:|---:|---:|
| He | `-250…0 µm` | 上游腔 | `1e-6 g/cm³` |
| V | `0…0.1 µm` | `0.1 µm` | `6.11 g/cm³` |
| CH | `0.1…2.1 µm` | `2.0 µm` | `1.0 g/cm³` |
| Ti | `2.1…2.2 µm` | `0.1 µm` | `4.54 g/cm³` |
| CH | `2.2…52.2 µm` | `50 µm` | `1.0 g/cm³` |
| He | `52.2…75 µm` | 下游腔 | `1e-6 g/cm³` |

当前二维场景保持这些 x 方向参数不变，但增加 y 方向横向：

- x：`[-300, 75] µm`
- y：`[-600, 600] µm`
- 所有材料沿 y 全宽铺满

### 1.2 为什么历史判据在 2D 会失败

历史模板用格心判断：

```fortran
if (xcent(i) >= bound1 .and. xcent(i) <= bound2) species = SHLD_SPEC
if (xcent(i) >= bound2 .and. xcent(i) <= bound3) species = SAMP_SPEC
if (xcent(i) >= bound3 .and. xcent(i) <= bound4) species = TARG_SPEC
if (xcent(i) >= bound4 .and. xcent(i) <= bound5) species = SAMP_SPEC
```

这对 1D 细网格可用，因为 1D `lrefine_max=8` 时最细 dx≈`0.0198 µm`，`0.1 µm` 的 V/Ti 可包含约 5 个格心。

但当前 2D 场景早期失败配置为：

- 基底网格：`nblockx=8`、`nxb=16`
- x 域宽 `375 µm`
- 基底 dx = `375 / (8×16) ≈ 2.93 µm`
- 即使 `lrefine=7`，dx≈`2.93 / 64 ≈ 0.0458 µm`
- V/Ti 厚度只有 `0.1 µm`，只有约 2.2 个格心宽度

因此，在粗网格上很可能没有任何格心落在 `[0,0.1] µm` 或 `[2.1,2.2] µm` 内。格心判据会直接把 V/Ti 判成 CH 或 He，导致薄层在初始帧消失或断裂。

为了让 V/Ti 在最高细化级有 5–10 个单元表达，当前最终配置为：

- `nblockx=10`、`nxb=32`
- 基底单元数 `10×32=320`
- 基底 dx = `375 / 320 ≈ 1.171875 µm`
- `lrefine=7` 时 dx≈`1.171875 / 64 ≈ 0.01831 µm`
- `0.1 µm / 0.01831 µm ≈ 5.46` 个单元

这正好落在用户要求的 5–10 格区间，同时避免把 `lrefine_max` 提高到 8/9 所带来的 block 数爆炸。

这正是本轮 bug 的物理根因：

- 旧 chk 中 Ti 在 `|y|≤80 µm` 的 16 个 10 µm 分箱里只有 2 个有效；
- V 虽然数组最大值不是 0，但在几何图和材料分类图中没有形成可读的连续层。

---

## 2. 历史模板做了什么

历史文件位于：

`flash/scenarios/private/tracer/VTi_oldstyle/ref/Simulation_initBlock.F90`

关键行为如下。

### 2.1 依赖接口

历史模板使用：

```fortran
use Grid_interface, ONLY : Grid_getBlkIndexLimits, &
     Grid_getCellCoords, Grid_putPointData, &
     Grid_getBlkPtr, Grid_releaseBlkPtr
use Driver_interface, ONLY: Driver_abortFlash
use RadTrans_interface, ONLY: RadTrans_mgdEFromT
```

它还保留了 MHD face-data 相关接口和 `sim_killdivb` 分支，尽管本场景不使用 MHD。

### 2.2 坐标读取

历史模板对每个块调用：

```fortran
call Grid_getBlkIndexLimits(blockId, blkLimits, blkLimitsGC)
allocate(xcent(blkLimitsGC(HIGH, IAXIS)))
call Grid_getCellCoords(IAXIS, blockId, CENTER, .true., &
     xcent, blkLimitsGC(HIGH, IAXIS))
```

也就是说，它读取的是 **cell center 坐标**，并包含 guard cell 维度。

### 2.3 层边界

历史模板计算：

```fortran
bound1 = sim_targetHeight
bound2 = bound1 + sim_shldRadius
bound3 = bound2 + sim_sampRadius
bound4 = bound3 + sim_targetRadius
bound5 = bound4 + sim_sampHeight
```

这部分当前实现仍然保留，因为它是 1D 真相源的直接继承。

### 2.4 材料选择逻辑

历史模板：

- `NDIM==1` 且 `sim_initGeom=="slab"`：用 x 格心判断 He/V/CH/Ti/CH/He；
- `NDIM==2/3` 且 `sim_initGeom=="slab"`：只要 `ycent(j) >= sim_targetHeight` 就设为 `TARG_SPEC`；
- `sim_initGeom` 为其他值时：按半径 `sqrt(x²+y²+z²) <= sim_targetRadius` 设为球靶。

这里的 2D 分支显然不适用于当前场景：

- 当前 x 才是堆叠方向；
- y 是横向，不能用来判断 Ti；
- 当前材料不是球形靶。

### 2.5 物种写入

历史模板给每个格子写入一个主物种：

```fortran
if (n == species) then
   Y_n = 1 - (NSPECIES-1)*sim_smallX
else
   Y_n = sim_smallX
endif
```

即每个格子近乎单材料，其他物种仅为数值地板。

这对薄层粗网格很危险：

- 如果格心不在薄层内，该层质量分数就是 `sim_smallX`；
- 即使单元实际与薄层有几何重叠，也不会写入任何 V/Ti 信息。

### 2.6 历史模板的其他遗留问题

历史模板还存在：

1. `CHAM_SPEC/TARG_SPEC/SHLD_SPEC/SAMP_SPEC/SAMP_SPEC` 中 `SAMP_SPEC` 重复声明；
2. 重复调用 `Grid_getBlkIndexLimits`；
3. MHD face-data 初始化在本场景无用；
4. `BDRY_VAR` 初始化在本场景无用；
5. 2D 分支与当前坐标映射不兼容；
6. 使用闭区间 `>= .and. <=`，边界点可能被后续条件覆盖；
7. 只依赖格心，无法表达部分重叠单元。

当前实现针对这些问题做了系统重写。

---

## 3. 当前实现做了什么

当前文件由 `vti_cartesian2d_one.py` 生成，落盘位置：

`flash/scenarios/private/tracer/VTi_cartesian2d_one/sim_input/Simulation_initBlock.F90`

下面按代码结构说明。

---

## 4. 当前实现逐段解析

### 4.1 文件头与 use 列表

当前实现：

```fortran
!! 2D Cartesian VTi: x is stack/laser axis, y is transverse and fully filled.
!! Sub-cell overlap initialization keeps 0.1 um V/Ti layers visible on coarse AMR.
subroutine Simulation_initBlock(blockId)
  use Simulation_data
  use Grid_interface, ONLY : Grid_getBlkIndexLimits, Grid_getBlkBoundBox, Grid_putPointData
  use RadTrans_interface, ONLY : RadTrans_mgdEFromT
```

差异：

- 删除了历史模板中不需要的 `Grid_getBlkPtr`、`Grid_releaseBlkPtr`、`Driver_abortFlash`；
- 新增 `Grid_getBlkBoundBox`，用于取得单元边界；
- 不再调用 `Grid_getCellCoords` 获取 x 格心，因为当前算法需要的是 x face 坐标；
- 保留了 `RadTrans_mgdEFromT`，因为仍是 3T + MGD 辐射。

### 4.2 变量声明

当前实现声明：

```fortran
real, dimension(LOW:HIGH, MDIM) :: boundBox
real :: b(5), lo(6), hi(6), ovv(6), rk(6), tk(6), tik(6), trk(6)
real :: dxCell, xl, xr, ov, wsum, yk
integer :: mk(6)
```

含义：

| 变量 | 含义 |
|---|---|
| `boundBox` | 当前块在非 guard-cell 区域的外边界 |
| `b(1:5)` | 5 个层边界：V 前、CH 前、Ti 前、后 CH 前、后 CH 后 |
| `lo(1:6)` | 6 个材料区间的左边界 |
| `hi(1:6)` | 6 个材料区间的右边界 |
| `ovv(6)` | 当前单元与 6 个区间的重叠长度 |
| `rk(6)` | 每个区间的名义密度 |
| `tk/tik/trk(6)` | 每个区间的 `tele/tion/trad` 初值 |
| `mk(6)` | 每个区间对应的物种常量编号 |
| `dxCell` | 当前 x 单元宽度 |
| `xl/xr` | 当前 x 单元左右 face |
| `wsum` | 质量权重和 `Σ rho_k overlap_k` |
| `yk` | 某物种质量分数 |

物种声明只保留一次：

```fortran
#ifndef CHAM_SPEC
  integer :: CHAM_SPEC = 1, TARG_SPEC = 2, SHLD_SPEC = 3, SAMP_SPEC = 4
#endif
```

历史模板的重复 `SAMP_SPEC` 已删除。

### 4.3 获取块边界

当前实现：

```fortran
call Grid_getBlkIndexLimits(blockId, blkLimits, blkLimitsGC)
call Grid_getBlkBoundBox(blockId, boundBox)
```

`boundBox(LOW, IAXIS)` 与 `boundBox(HIGH, IAXIS)` 是当前块在 x 方向的外边界。

这一点非常关键：

- `Grid_getCellCoords(..., CENTER, ...)` 给的是格心；
- 子胞重叠算法需要的是 face；
- 历史模板只有格心，无法知道单元是否跨过薄层边界；
- 当前实现用 bbox + `blkLimits` 重建 face，不依赖 guard cell 坐标数组尺寸。

### 4.4 六个轴向区间

当前实现把 x 轴分成 6 个区间：

```fortran
lo = (/ boundBox(LOW, IAXIS), b(1), b(2), b(3), b(4), b(5) /)
hi = (/ b(1), b(2), b(3), b(4), b(5), boundBox(HIGH, IAXIS) /)
```

对应关系：

| m | 区间 | 材料 | 物种常量 | 名义密度 |
|---:|---|---|---|---:|
| 1 | `[xmin_block, b1]` | 上游 He | `CHAM_SPEC` | `1e-6` |
| 2 | `[b1, b2]` | V | `SHLD_SPEC` | `6.11` |
| 3 | `[b2, b3]` | CH | `SAMP_SPEC` | `1.0` |
| 4 | `[b3, b4]` | Ti | `TARG_SPEC` | `4.54` |
| 5 | `[b4, b5]` | CH | `SAMP_SPEC` | `1.0` |
| 6 | `[b5, xmax_block]` | 下游 He | `CHAM_SPEC` | `1e-6` |

其中：

```fortran
b(1) = sim_targetHeight              ! 0
b(2) = b(1) + sim_shldRadius          ! +0.1 µm
b(3) = b(2) + sim_sampRadius          ! +2.0 µm
b(4) = b(3) + sim_targetRadius        ! +0.1 µm
b(5) = b(4) + sim_sampHeight          ! +50 µm
```

注意物种绑定顺序不是堆叠顺序：

- setup 中是 `species=cham,targ,shld,samp`
- 当前 Fortran 常量为：`CHAM_SPEC=1`、`TARG_SPEC=2`、`SHLD_SPEC=3`、`SAMP_SPEC=4`
- 当前 `mk(6)` 按堆叠顺序给出：`CHAM, SHLD, SAMP, TARG, SAMP, CHAM`

这避免了历史模板中“物种编号与层顺序混淆”的问题。

### 4.5 单元 face 重建

当前实现：

```fortran
dxCell = (boundBox(HIGH, IAXIS) - boundBox(LOW, IAXIS)) / &
         real(blkLimits(HIGH, IAXIS) - blkLimits(LOW, IAXIS) + 1)

xl = boundBox(LOW, IAXIS) + real(i - blkLimits(LOW, IAXIS)) * dxCell
xr = xl + dxCell
```

这等价于用块内单元编号重建每个 x 单元的左右 face：

\[
x_L = x_{\min,\text{block}} + (i-i_{\min}) \Delta x
\]

\[
x_R = x_L + \Delta x
\]

其中 \(\Delta x\) 是当前块在当前细化级别下的 x 单元宽度。

这与 `Grid_getCellCoords(CENTER)` 得到的格心满足：

\[
x_c = \frac{x_L+x_R}{2}
\]

但 face 信息比格心信息更适合处理薄层。

### 4.6 子胞重叠长度

当前实现：

```fortran
do m = 1, 6
   ov = max(0.0, min(xr, hi(m)) - max(xl, lo(m)))
   ovv(m) = ov
   if (ov <= 0.0) cycle
   ...
end do
```

数学表达为：

\[
\ell_m = \max\left[0, \min(x_R, b_{m+1}) - \max(x_L, b_m)\right]
\]

其中 \(\ell_m\) 是当前单元与第 \(m\) 个材料层在 x 方向的重叠长度。

这个公式有几个重要性质：

1. 若单元完全在某层内，则 \(\ell_m = \Delta x\)；
2. 若单元跨过层边界，则各层按实际重叠长度分配；
3. 若单元与薄层只有很小重叠，\(\ell_m>0\)，薄层不会完全消失；
4. 若单元完全不在层内，\(\ell_m=0\)。

历史模板没有 \(\ell_m\) 概念，只有“中心在/不在”。

### 4.7 密度与温度的质量加权

当前实现：

```fortran
wsum = 0.0
rho = 0.0
tele = 0.0
tion = 0.0
trad = 0.0
ovv = 0.0
do m = 1, 6
   ov = max(0.0, min(xr, hi(m)) - max(xl, lo(m)))
   ovv(m) = ov
   if (ov <= 0.0) cycle
   wsum = wsum + rk(m) * ov
   rho = rho + rk(m) * ov
   tele = tele + rk(m) * ov * tk(m)
   tion = tion + rk(m) * ov * tik(m)
   trad = trad + rk(m) * ov * trk(m)
end do
rho = rho / dxCell
if (wsum > 0.0) then
   tele = tele / wsum
   tion = tion / wsum
   trad = trad / wsum
end if
```

密度：

\[
\rho = \frac{\sum_m \rho_m \ell_m}{\Delta x}
\]

这是 x 方向体积平均，也就是面密度除以单元宽度：

\[
\rho \Delta x = \sum_m \rho_m \ell_m
\]

温度按质量权重平均：

\[
T_e = \frac{\sum_m \rho_m \ell_m T_{e,m}}{\sum_m \rho_m \ell_m}
\]

同理：

\[
T_i = \frac{\sum_m \rho_m \ell_m T_{i,m}}{\sum_m \rho_m \ell_m}
\]

\[
T_r = \frac{\sum_m \rho_m \ell_m T_{r,m}}{\sum_m \rho_m \ell_m}
\]

这点很重要：

- 不能用算术平均温度，因为 He 与 V/CH/Ti 密度差达 6 个量级；
- 用质量权重可以避免 `1e-6` 的 He 与 `6.11` 的 V 被等权平均；
- 初始三温目前都来自同一初值，但算法对未来不同初值仍稳健。

### 4.8 物种质量分数

当前实现：

```fortran
if (NSPECIES > 0) then
   do n = SPECIES_BEGIN, SPECIES_END
      yk = 0.0
      do m = 1, 6
         if (mk(m) == n) yk = yk + rk(m) * ovv(m)
      end do
      if (wsum > 0.0) yk = yk / wsum
      call Grid_putPointData(blockId, CENTER, n, EXTERIOR, axis, &
           sim_smallX + (1.0 - real(NSPECIES) * sim_smallX) * yk)
   end do
end if
```

某物种 \(s\) 的质量分数为：

\[
Y_s = \frac{\sum_{m: \text{species}(m)=s} \rho_m \ell_m}
           {\sum_j \rho_j \ell_j}
\]

这符合 FLASH 物种变量的定义：物种数组存的是质量分数，不是体积分数。

当前实现还保留了 `sim_smallX` 数值地板：

\[
Y_s^{\text{stored}} =
\text{smallX} + (1 - N_{\text{species}}\,\text{smallX})Y_s
\]

如果 \(Y_s=0\)，存储值约为 `smallX`；如果 \(Y_s=1\)，存储值约为 \(1-(N-1)\text{smallX}\)。这样既保证数值稳定，又保证归一化。

### 4.9 写入变量

当前实现写入：

```fortran
call Grid_putPointData(blockId, CENTER, DENS_VAR, EXTERIOR, axis, rho)
call Grid_putPointData(blockId, CENTER, TEMP_VAR, EXTERIOR, axis, tele)
#ifdef FLASH_3T
call Grid_putPointData(blockId, CENTER, TION_VAR, EXTERIOR, axis, tion)
call Grid_putPointData(blockId, CENTER, TELE_VAR, EXTERIOR, axis, tele)
call RadTrans_mgdEFromT(blockId, axis, trad, tradActual)
call Grid_putPointData(blockId, CENTER, TRAD_VAR, EXTERIOR, axis, tradActual)
#endif
```

含义：

- `DENS_VAR`：质量加权平均密度；
- `TEMP_VAR` 与 `TELE_VAR`：电子温度；
- `TION_VAR`：离子温度；
- `TRAD_VAR`：由 `trad` 转到辐射能量密度后的值，仍走 FLASH 的 `RadTrans_mgdEFromT`。

注意：`trad` 是温度输入，`TRAD_VAR` 是辐射能量密度变量，二者不是同一个物理量。这一点与历史模板一致。

---

## 5. 当前实现相比历史模板的关键差异总览

| 项目 | 历史模板 `VTi_oldstyle/ref` | 当前实现 `VTi_cartesian2d_one` |
|---|---|---|
| 场景维度 | 主要为 1D 精确复现 | 2D Cartesian |
| x 角色 | 1D 堆叠方向 | 2D x，激光/堆叠方向 |
| y 角色 | 1D 无 y；2D 分支错误地按 y 判 Ti | 横向，所有材料沿 y 铺满 |
| 材料判据 | cell center 落在哪层就整格单材料 | 单元与每层的 x 重叠长度 |
| 坐标来源 | `Grid_getCellCoords(CENTER)` | `Grid_getBlkBoundBox` + `blkLimits` 重建 face |
| 是否支持跨层单元 | 否 | 是 |
| 薄层处理 | 格心落空则层消失 | 只要有重叠就有质量贡献 |
| 物种数组 | 单一主材料 + `smallX` 地板 | 质量分数混合 + `smallX` 地板 |
| 密度 | 单一材料名义密度 | `Σ rho_k overlap_k / dx` |
| 温度 | 单一材料初值 | 按质量权重混合 |
| 2D slab 分支 | `if (ycent>=sim_targetHeight) TARG_SPEC` | 删除；不使用 y 判材料 |
| 球形分支 | 有 | 删除 |
| MHD face 初始化 | 有 `sim_killdivb` 分支 | 删除 |
| `BDRY_VAR` | 有 | 删除 |
| 重复 `SAMP_SPEC` | 有 | 删除 |
| 重复 `Grid_getBlkIndexLimits` | 有 | 删除 |
| 与 AMR 的关系 | 依赖 1D 高细化让格心落入薄层 | 粗网格也有薄层贡献，AMR 负责锐化 |

---

## 6. 为什么当前实现能修复 V/Ti 问题

### 6.1 历史失败机制

以 Ti 层为例：

- Ti 位于 `2.1–2.2 µm`
- 早期失败配置的粗网格基底 dx≈`2.93 µm`
- 如果某个基底单元覆盖 `[0, 2.93] µm`，其格心在 `1.465 µm`
- 按历史格心判据，这个单元会被判成 CH，而不是 Ti
- Ti 层虽然有 `0.1 µm` 厚度，但因为没有任何格心落入 `[2.1,2.2]`，初始帧完全没有 Ti

V 层同理：

- V 位于 `0–0.1 µm`
- 单元 `[0,2.93] µm` 的格心在 `1.465 µm`，直接被判成 CH
- V 在粗网格上消失

### 6.2 当前成功机制

同一个 `[0,2.93] µm` 单元：

- 与 V 层重叠 `0.1 µm`
- 与 CH 层重叠 `1.9 µm`
- 与 Ti 层重叠 `0.1 µm`
- 与后 CH 重叠 `0.83 µm`

于是当前实现会写入：

\[
\rho = \frac{6.11\times0.1 + 1.0\times1.9 + 4.54\times0.1 + 1.0\times0.83}{2.93}
\]

物种质量分数也会按同样的质量权重分配：

\[
Y_{\mathrm{V}} = \frac{6.11\times0.1}{\sum_m \rho_m \ell_m}
\]

\[
Y_{\mathrm{Ti}} = \frac{4.54\times0.1}{\sum_m \rho_m \ell_m}
\]

因此粗网格上 V/Ti 不会消失，只是被“涂抹”到跨层单元中。随后 AMR 把这些单元细化，V/Ti 贡献逐步收敛到真实薄层宽度。

### 6.3 为什么这不是“臆造材料”

当前实现没有人为制造额外材料，而是对每个单元做质量守恒意义下的体积平均：

- 单元总质量 = 各材料在单元内质量之和；
- 物种质量分数 = 各材料质量占单元总质量的比例；
- 当 AMR 足够细时，跨层单元宽度趋近于 0，单元趋近于单材料。

这是标准的有限体积初始化思想。

---

## 7. 与 `Grid_markRefineDerefine.F90` 的配合

当前场景的 AMR 规则与本次修复密切相关。

### 7.1 物种驱动分级

`Grid_markRefineDerefine.F90` 会读取当前物种质量分数：

- 含 `shld` 或 `targ`：x 一级；
- 含 `samp`：x 二级，并按到 `shld/targ` 的距离衰减；
- 仅 `cham`：x 三级。

如果 `Simulation_initBlock.F90` 只在格心落入薄层时写入 `shld/targ`，AMR 根本看不到薄层，也就无法细化。

当前子胞重叠初始化保证粗网格中也有 `shld/targ` 质量分数，AMR 才能正确识别并细化。

### 7.2 初始播种窗口

修复后的播种参数：

- `sim_refineSeedXEndCm = 2.5e-4 cm = 2.5 µm`
- `sim_refineSeedYMaxCm = 1.0e-2 cm = 100 µm`
- `sim_refineSeedPasses = 6`

这保证：

- x 覆盖 V/CH/Ti；
- y 覆盖用户关注的 `|y|≤80 µm`；
- 核心区从 level 1 连续细化到 level 7。

### 7.3 为什么不能全 y 最高级细化

如果对整个 y∈[-600,600] µm 都强制 `lrefine=7`，block 数会爆炸。当前策略是：

- 核心 `|y|≤100 µm` 强制播种；
- 其他区域依靠 `dens/tele` 梯度与物种分级细化；
- 子胞重叠保证即使未最高级细化，V/Ti 也不会消失。

这是“物理正确性”和“计算可行性”的折中。

---

## 8. 验收证据

### 8.1 基线（旧 chk）

`analysis/hpc/initial_fix/round_00/tables/verify_summary.md`：

- leaf blocks：2462
- V core bins：14/16
- Ti core bins：2/16
- refine core ≥7：0.000
- 总体 FAIL

这直接对应你观察到的现象：Ti 在 `|y|≤80 µm` 内断裂，V 不可读。

### 8.2 修复后小 tmax 迭代

`round_01` 与 `round_02`：

- leaf blocks：5894
- V core bins：16/16
- Ti core bins：16/16
- refine core ≥7：0.974
- `dens_shld_max = 6.11`
- `dens_targ_max = 4.54`
- 总体 PASS

### 8.3 最终标准复跑

- `run_id = fixfinal`
- JobID：`4987215`
- 4 任务
- `tmax = 1e-13`
- `STEP 4987215.0 COMPLETED`
- `FLASH_JOB_DONE`
- `analysis/hpc/initial_fix/final/tables/verify_summary.md` 全部 PASS

---

## 9. 当前实现的特性清单

### 9.1 优点

1. **薄层鲁棒**：V/Ti 厚度小于网格时仍可被初始化。
2. **质量守恒**：单元质量按重叠长度加权，不会凭空增减。
3. **物种归一化**：质量分数按质量贡献分配，并用 `smallX` 保持数值稳定。
4. **2D 坐标正确**：x 为堆叠方向，y 为横向，不再误用历史 2D slab 分支。
5. **AMR 友好**：粗网格中也有 `shld/targ` 信号，可被物种驱动细化捕获。
6. **可扩展**：1/2/3 µm 场景只需改 `sim_sampRadius`，算法不需改。
7. **去冗余**：删除重复声明、无效 MHD 分支、无效 BDRY_VAR 分支。
8. **可验证**：配套 `verify_initial_frame.py` 做定量验收。

### 9.2 限制

1. **粗网格上薄层被体积平均**：不是几何锐利界面；需要 AMR 收敛。
2. **混合材料单元依赖 EOS 表支持**：当前 4 张 cn4 表与多物种框架支持质量分数混合；若换材料表需重新核查。
3. **温度是质量加权平均**：对跨层单元的辐射初值是一种近似；AMR 收敛后误差降低。
4. **当前只做 x 方向重叠**：因为层只沿 x 变化，y 方向均匀；若未来 y 方向也分材料，需要扩展为 2D overlap。
5. **AMR 核心区之外不是最高级**：全 y 区域是“存在性正确”，不是“几何锐利”。

---

## 10. 修改与维护指南

### 10.1 如果要切换到 1 µm 或 3 µm CH 厚度

只改 par/Config 中：

```text
sim_sampRadius = 1.0e-4   # 1 µm
# 或
sim_sampRadius = 3.0e-4   # 3 µm
```

当前 `Simulation_initBlock.F90` 会自动重算：

- `b(3)`
- `b(4)`
- `b(5)`
- 6 个区间的重叠长度

不需要改 Fortran 初始化逻辑。

### 10.2 如果要加新层

需要同步修改：

1. `Simulation_data.F90`：增加新层的密度/温度参数；
2. `Simulation_init.F90`：读取新参数；
3. Config / `EXTRA_CONFIG_PARAMS`：注册新参数；
4. `Simulation_initBlock.F90`：把 6 个区间扩展为 N 个区间；
5. `Grid_markRefineDerefine.F90`：如新层需优先细化，加入物种分级；
6. `verify_initial_frame.py`：增加新层验收指标。

### 10.3 不要做的事

- 不要恢复格心判据；
- 不要把 V/Ti 厚度改大来“让图好看”；
- 不要为了全 y 可读而全域最高级细化；
- 不要用 `coordinates` 当逐格坐标做验收；
- 不要把 `dens_shld`/`dens_targ` 误认为原始 HDF5 变量，它们是 output_pro 派生量；
- 不要把 `tele` 当成 eV，output_pro/DATA_CONFIG 中 raw `tele` 是 K。

---

## 11. 相关文件索引

| 文件 | 作用 |
|---|---|
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/vti_cartesian2d_one.py` | 生成当前 `Simulation_initBlock.F90`、par、Config、AMR 源 |
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/sim_input/Simulation_initBlock.F90` | 当前实际编译使用的初始化源 |
| `flash/scenarios/private/tracer/VTi_oldstyle/ref/Simulation_initBlock.F90` | 历史 1D 模板 |
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/sim_input/Grid_markRefineDerefine.F90` | 当前 AMR 规则 |
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/scripts/verify_initial_frame.py` | 初始帧 V/Ti 层定量验收 |
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/scripts/iterate_initial_frame.py` | HPC 迭代驱动 |
| `flash/scenarios/private/tracer/VTi_cartesian2d_one/analysis/hpc/initial_fix/` | 修复证据目录 |
| `flash/output_pro/FLASH物理量说明.md` | 物理量单位与派生量定义 |
| `skills/flash-output-analysis/SKILL.md` | FLASH 输出分析与坐标纪律 |

---

## 12. 结论

当前 `Simulation_initBlock.F90` 不是历史模板的简单 2D 移植，而是针对二维 AMR 与 0.1 µm 薄层重新设计的初始化器：

- 历史模板依赖格心落在薄层内；
- 当前实现依赖单元与薄层的真实重叠；
- 历史模板在 2D 下会误用 y 判材料；
- 当前实现固定 x 为层堆叠方向；
- 历史模板每个格子一个材料；
- 当前实现每个格子可以承载多材料质量分数；
- 历史模板让 V/Ti 在粗网格上消失；
- 当前实现使 V/Ti 在任何细化级别都有正确质量贡献，并通过 AMR 逐步锐化。

最终 HPC 初始帧验收已经全部 PASS，当前实现可作为 1/2/3 µm 场景家族的共同初始化基线。
