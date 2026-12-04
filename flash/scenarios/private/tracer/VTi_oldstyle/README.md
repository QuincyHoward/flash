# VTi_oldstyle

> 最后核对：2026-12-04 · commit 5970a5c

`VTi_oldstyle` 保存两条线：

1. **exact-clone（本轮主线）**：`VTiOld1/2/3`，以三组 `ReDo042sp_CH042sp{1,2,3}um8.00e-02` 旧 runfiles 为唯一真相源，逐字节复现输入。
2. **L500（历史扩展）**：`VTi1L500/VTi2L500/VTi3L500`，扩展计算域到 `-500/+150 µm`、tmax=2.5 ns，不用于“逐字节一致”验收。

## 复现口径

- 旧 `flash.par` 逐字节复制，只允许 `sim_sampRadius` 由 1/2/3 µm 决定。
- 5 个 F90 与 4 张实际使用 `.cn4` 逐字节复制自对应旧 runfiles。
- `setup_params` 按深度分别取旧文件；`Config` 由对应深度的 `setup_params` 重建。旧 runfiles 未保存原版 `Config`，因此它无法做逐字节哈希核验。
- 源 `Makefile` 是 `SimulationMain` 片段；旧 runfiles 中的 `Makefile` 是 setup 生成的 objdir 产物，两者不可混为一谈。WSL setup 后可用 `verify_exact_inputs.py --objdir ...` 核验 objdir Makefile。

## 常用命令

```bash
# 生成三套 exact 输入并核验
python exact_builder.py
python verify_exact_inputs.py

# 只生成 2 µm 输入
python VTiOld2.py --gen-only

# WSL 跑 2 µm exact-clone
FLASH_SIM_USER_DIR=QC python VTiOld2.py

# output_pro + yt 分析：新算例 x-t、old-vs-exact 剖面与标量曲线
python plot_exact_2um.py --depth 2

# 初始帧/时间序列对照
python compare_old_new_chk.py --depth 2 --new <chk_0000>
python compare_old_new_series.py --depth 2
```

所有输出分析统一使用 `flash.output_pro.loader.FlashDataLoader` 的 `extraction_mode="yt"`，只取叶子块；x-t 图使用真实逐帧时间坐标的 `pcolormesh`。
