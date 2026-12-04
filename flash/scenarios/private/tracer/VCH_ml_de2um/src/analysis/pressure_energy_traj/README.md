# 压力轨迹平均与能量积分曲线

> 最后核对：2026-12-04 · commit 5970a5c

读取 `../data/tracer_series_ext.csv`，出两类图：
- 压力系列 `pres_Mbar/pele_Mbar/pion_Mbar/prad_Mbar` 在示踪层半高窗口内的区域平均值随时间演化（线性 y）。
- 能量积分 `E_eele/E_eion/E_rad/E_eint/E_ener` 随时间演化，口径 `E = ∫_{xl}^{xr} ρ·e dx [erg/cm²]`。

`eele/eion/erad/eint/ener` 是比能 [erg/g]，必须乘密度后在窗口内积分；漏乘 ρ 会虚报能量（见 `flash/output_pro/FLASH物理量说明.md` §2.7/§3.8/§5.2）。

```bash
cd <repo>
python flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/pressure_energy_traj/plot_pressure_energy_traj.py
```

产物：`figures/fig_<quantity>_vs_t_linear.png` 共 9 张，5 个 tar 不同线型。
