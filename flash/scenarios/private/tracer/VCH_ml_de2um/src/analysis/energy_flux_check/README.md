# 能量通量闭合检验（1D）

> 最后核对：2026-12-04 · commit 5970a5c

基于 WSL FLASH4.8 源码逐行核对（2026-12-02）：

| 物理项 | 源码 | 口径 |
|---|---|---|
| 总能通量 | `hy_uhd_prim2flx.F90:54,72` | `E=0.5ρu²+P/(γ−1)`，`F=(E+P)·velx` |
| 3T 分量平流 | `hy_uhd_unsplitUpdateMultiTemp.F90:387-395` | `HY_EELE/EION/ERAD_FLUX` 分别由 xflux 给出 |
| 辐射源项 | `MGD/RadTrans.F90` | `emis/absr`；`q_r_diff=-mgdc·∇(3prad)` 为历史诊断占位，`MGDC_VAR` 非限流扩散系数，定量通量见 ecl 场景 `q01..q10` |
| 电子热流 | `Diffuse/ThermalConduction` | `q_ele=-cond·∇tele` |
| 能量积分 | `FLASH物理量说明.md` §2.7 | `E=∫ρ·e dx`，漏乘 ρ 是历史事故 |

## 单位与符号

- `E_tot = ∫U dx` [erg/cm²]，`U=ρ(eele+eion+erad)+0.5ρvelx²` [erg/cm³]
- `F_mat=(U+pres)·velx` [erg/cm²/s]，`F_R−F_L` 为净流出
- `Q_las=d/dt ∫ρ·depo dx` [erg/cm²/s]（depo 为 PER_MASS erg/g）
- `residual = dE/dt + (F_R−F_L) − Q_las`；移动窗口另需边界修正，本脚本 CSV 提供 xl/xr，残差图使用全域为主

注意：`emis/absr` 是辐射与物质之间的内部交换，对**总能量闭合不重复计入外源**，仅用于辐射分量诊断。

### 残差解释（重要，实测 2026-12-02）

当前全域残差图不是“已闭合到零”的终极账本，而是**诊断版闭合**：
- `depo` 每个 chk 是该时刻步沉积值，`Q_las_rate = ∫ρ·depo dx / dt` 只近似该时刻激光功率；与 `dE/dt` 的 10 ps 时间差分不同步。
- FLASH 3T 的 `eint≈eele+eion+erad` 与 `E=0.5ρu²+P/(γ−1)` 两套口径在表格 EOS + 电离能下不完全等价；本脚本以源码 `hy_uhd_prim2flx.F90` 的 `E/P` 口径为主，同时输出 `E_3T` 对照。
- 电子热流和辐射扩散通量在 AMR 上用统一网格梯度重建，边界通量只取 `F_mat`；未包含完整 Riemann 面通量、粘性/数值扩散、边界注入和辐射 BC 贡献。
- 因此 `fig_closure_residual_domain.png` 的残差用于定位缺失项与量级，不应直接解释为能量不守恒。要进一步闭合，需要输出 FLASH 面通量（face flux）或在源码级累积各物理单元源项。

所有通量场、源项和窗口边界已在 CSV/x-t 图中给出，便于逐项核查。

## 复现

```bash
cd <repo>
export OPENBLAS_NUM_THREADS=1
python .venv-win/Scripts/python.exe flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_flux_check/energy_flux_check.py --workers 4
python .venv-win/Scripts/python.exe flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_flux_check/plot_energy_flux.py
python .venv-win/Scripts/python.exe flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_flux_check/plot_flux_xt.py
```

## 产物

- `data/variable_availability.txt` — chk 变量审计（29/29 可用）
- `data/energy_flux_frame.csv` — 966 行：161 帧 × 6 scope（domain + 5 tar）
- `figures/fig_*_vs_t.png` — 能流/残差时间曲线（10 张）
- `figures/fig_*_xt.png` — 物质/电子/辐射能流 x-t 图（3 张）

所有 chk 只读；不覆盖既有 `figures/`、`xt_maps/`、`pressure_energy_traj/` 产物。
