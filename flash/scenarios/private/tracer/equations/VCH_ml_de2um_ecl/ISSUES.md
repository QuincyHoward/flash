# 能量闭合验证问题闭环记录

## 结论
本地 WSL 与 HPC 短测均 PASS。所有问题已定位并修复。

## 已解决问题

1. **HDF5 `name already exists` on `r001`**
   - 现象：checkpoint 创建 dataset `r001` 失败。
   - 根因：MGD 已内置输出 `r001..r010`，Config 再次声明造成同名变量。
   - 修复：不再在 Config 声明 `r001..r010`；RadTrans 只导出自定义 `q01..q10/s01..s10`，群能量直接复用 MGD 内置变量。

2. **MGD 非群变量长名截断冲突**
   - 现象：`nonrep_mgdr_*` 超过 4 字符，截断后可能重复。
   - 修复：`patch_flash_maps.py` 在 setup 后将生成的 map 文件映射为唯一短名 `mg01..mg10`。

3. **setup 将 SimulationMain 覆盖件改成源码软链接**
   - 修复：run/submit shell 在 setup 后重新复制全部本地 F90 覆盖件，并用 md5sum 校验目标文件。

4. **ifort 无法构建自定义 `Simulation_EfluxCheck.o`**
   - 修复：所有 helper 内联到标准 `Driver_evolveFlash.F90`、`Driver_sourceTerms.F90`、`RadTrans.F90`，不新增 Makefile 自定义对象。

5. **Hydro 段错误 / malloc invalid size**
   - 现象：Driver 插桩后运行崩溃。
   - 根因 A：FLASH block ID 可为负数，不能用作数组索引。
   - 修复 A：快照数组改用块列表位置 `b` 索引。
   - 根因 B：FLASH 内格索引到 17，而数组第二维是 NXB=16。
   - 修复 B：快照数组第二至四维扩大为 `NXB+8/NYB+8/NZB+8`。

6. **AMR 重网格破坏逐 cell 闭合**
   - 现象：cell 数从 32768 变化，identity 失败。
   - 修复：`lrefine_min=lrefine_max=lrefine_min_init=9` 且 `nrefs=2000000000`，短测期间网格身份稳定。

7. **`cox` 在 `cso` 更新前计算**
   - 现象：`cso-(cla+chx+cox)` 相对残差为 1。
   - 修复：Driver 在 `ecl_accumulate(CSO_VAR)` 后调用 `ecl_finalize_source()` 直接写 `cox`。

8. **HPC 旧版 Python 不支持 `Path.write_text(newline=)`**
   - 修复：`patch_flash_maps.py` 改为 `open(..., newline="\n")`。

## 验证结果
- 本地 chk：5 帧，32768 cells，46/46 变量，PASS。
- HPC 0.4 ns 增强脉冲作业 4991430：41 帧，0→0.400002 ns，32768 cells，46/46 变量，PASS。
- 总量残差：0。
- 源项拆分残差：0。
- 分量残差 L∞：HPC 最大 8.51e-16。
- 分群能量一致性：`sum(r001..r010)` 与 `erad` 相对差最大 3.28e-16。
- HPC chk 通过 6 线程并行回收：41/41 chk + 日志，零失败、零 `.part`。

口径说明：
- 总量、源项拆分、分量三条残差由插桩同一组差分构造，属于算术自洽检查；PASS 证明“已包裹算子的贡献之和等于累计总量”，不单独证明没有漏包裹某个改变 \(U\) 的算子，算子完整性需结合 Driver 调用点清单核对。
- 分群能量一致性只写入 `group_closure.csv`，未进入 `analyze_driver_closure.py` 的 PASS gate；上文 `<1e-4` 是本核查额外采用的判据。
