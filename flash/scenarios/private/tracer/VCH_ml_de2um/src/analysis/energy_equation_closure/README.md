# 逐位置能量方程闭合检验

> 最后核对：2026-12-04 · commit 5970a5c

目标：用已下载的 1.6 ns chk，在每个时间区间、每个空间位置重建能量密度、能流散度和源项，判断何种公式组合能使能量守恒残差接近零。不是轨迹平均，也不是全域积分诊断。

> 状态：本分析是历史候选方案，已被 `flash/scenarios/private/tracer/equations/VCH_ml_de2um_ecl/` 插桩场景取代；后者直接导出算子前后差分，闭合结论见其分析文档。

## 方程

`R_i = (U_i^{n+1}-U_i^n)/dt + divF_i - S_i`

候选：
- `U`: `0.5ρu²+P/(game-1)`、`ρ·ener`、`0.5ρu²+ρ·eint`、`0.5ρu²+ρ(eele+eion+erad)`
- 物质通量：`(U+P)u`，`P=pres` 或 `pele+pion+prad`
- 电子热流：`q_e=-cond·∇tele`
- 辐射扩散：`q_r=-mgdc·∇(3prad)` 或 `-mgdc·∇(aTrad⁴)`（历史候选；源码核对表明 `MGDC_VAR` 是临时累加器、非限流扩散系数，限流后 \(D_g\) 在 `COND_VAR`）
- 激光源：`ρ·depo/dt`、`Δ(ρ·depo)/dt`、`Δdepo/dt`
- 辐射源：`off`、`emis-absr`、`(emis-absr)·erad`
- 时间离散：left / right / trapezoid

## 复现

```bash
cd <repo>
export OPENBLAS_NUM_THREADS=1
PY=.venv-win/Scripts/python.exe
$PY flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_equation_closure/audit_chk_variables.py
$PY flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_equation_closure/evaluate_closure.py --workers 8 --sample-step 10
$PY flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_equation_closure/component_closure.py --step 10
$PY flash/scenarios/private/tracer/VCH_ml_de2um/src/analysis/energy_equation_closure/plot_closure_evidence.py
```

## 输出

- `data/variable_audit.csv`：能量相关变量存在性
- `data/method_scores.csv`：候选公式评分
- `data/cell_closure.csv`：最佳方法逐位置残差样本
- `data/component_closure.csv`：电子/离子/辐射分量残差
- `figures/`：残差 x-t、评分图、分量图

原始 chk 只读。若残差无法接近零，报告会列出缺失项和不插桩情况下不可验证的物理项，并给出 ≤4 字符插桩变量方案，不伪造闭合结论。
