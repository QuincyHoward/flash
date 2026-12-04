# SNB 新变量加入核查案例

> 本文件沉淀 SNB 场景中“新增诊断变量”的工程经验，与 `ecl-radiation-case.md` 互补。脚本留在仓库原位，不复制到 skill。

## 1. 变量清单

SNB 非局域热传导诊断变量共 18 个：

```text
QESH QEFL QENL NELE MFPE MFPR QESX QESY GRQX GRQY
GRAQ CORQ QEXG QEYG GRGX GRGY GRQG COGQ
```

另有激光沉积变量：

```text
VARIABLE lase TYPE: PER_VOLUME
```

HDF5 dataset 名通常为小写（如 `qenl`），源码使用 `<NAME>_VAR` 宏引用索引。

## 2. 三段接力链路

主文档：`flash/input_gen/FLASH输出新变量的设置.md`。

1. **Config 声明（编译期）**：`VARIABLE QENL` 或 `VARIABLE lase TYPE: PER_VOLUME`。声明顺序即编号顺序，中间插变量会使后续索引 +1。
2. **源码写入（运行期）**：例如 `diff_advanceTherm.F90` 中 `solnVec(QENL_VAR,i,j,1) = ...`。Config 只开槽位，没人写就全 0。
3. **par 白名单（输出期）**：`plot_var_N` 只输出点名变量；chk 存全量 unk，plt 不是。

Gate：新增 `VARIABLE` 后必须重新 setup + make；只改 `plot_var` 是纯运行时变更。

## 3. Config 基座

SNB 工程 Config 基座：`flash/scenarios/private/SNB/SNB/source/snb_package/Config`。

- 缺失 `VARIABLE` 时典型报错：`Symbol 'qesh_var' has no IMPLICIT type`。
- 不要从“干净生成器结果”起步后忘记追加 SNB 18 变量。
- 项目场景由 `ConfigGenerator` 生成基础段后追加诊断段，避免重生成覆盖自定义声明。

## 4. Flash.h 与索引纪律

- setup 由 Config 生成 `objdir/Flash.h`，如 `#define QENL_VAR 35`。
- 源码中永远使用 `<NAME>_VAR` 宏，不硬编码数字。
- 检查 `Flash.h` 中每个新变量宏存在，是 setup 成功的直接证据。
- `unknown names` 是 HDF5 中变量名→索引映射的权威来源；其数据为 repr 定宽字符串，存在性检查用子串匹配或 `.decode().strip()`。

## 5. plot_var 白名单

- `plot_var_N` 必须从 1 连续编号。
- 上限 12 项；第 13 项起被静默忽略。
- 需要更多诊断时优先使用 chk 全量输出或后处理派生变量，不要盲目追加 plt 白名单。

## 6. 覆盖件工程纪律

权威参考：`skills/flash-scenario-setup/references/SNB_FLASH_reference.md`、本场景 `docs/09_原始参考实现与当前设置.md`。

- SNB 场景使用 9 个 F90 覆盖件，放在 `source/Simulation/SimulationMain/<SimName>/`。
- 放错目录会静默不生效；检查 objdir 软链指向。
- setup 可能把同名覆盖件改成源码软链；setup 后必须重拷并校验 sha256/md5。
- 部署单元建议包含 17 文件指纹，作为可复现性锚点。

## 7. chk 健康 gate

可复用脚本：`flash/scenarios/private/SNB/SNB/scripts/analysis/chk_probe.py`。

检查项：
- `real scalars` 中 `dt` 是否实际钳位，不看 par 文本。
- ρmax 走势与质量守恒。
- 温度单位双恒等式自检。
- 差异出现在第 1 帧时查初始/求解器配置，不归因于数值累积。

## 8. 分群与分享检查

可复用脚本：
- `scripts/analysis/verify_gpdump.py`、`scripts/analysis/snb_group_pipeline.py`：分群诊断验证。
- `scripts/generate/gen_scene.py`：生成期受控性自检与键集差分。
- `scripts/check_share_safety.py`：分享红线检查（类型、目录、内容闸门）。

## 9. 常见坑

| 症状 | 根因 | 处理 |
|---|---|---|
| `Symbol ... has no IMPLICIT type` | Config 缺 VARIABLE | 以 SNB Config 基座补齐 18 变量 |
| 变量全 0 | 只声明未写入 | 检查源码 `<NAME>_VAR` 写入 |
| plt 看不到变量 | 未进 `plot_var` 或超 12 项 | 检查白名单连续性，改用 chk |
| 改动不生效 | 覆盖件放错目录或被 setup 软链覆盖 | 放到 `SimulationMain/<SimName>`，setup 后重拷并校验 |
| ρmax 崩塌 | `gr_hypreUseFloor` 未关、dtmax 不对 | 按 `flash-scenario-setup` 铁律处理 |

## 10. 可复用清单

- 主流程：`flash/input_gen/FLASH输出新变量的设置.md` §7/§8。
- 权威参考：`skills/flash-scenario-setup/references/SNB_FLASH_reference.md`。
- 坑位：`flash/scenarios/private/SNB/SNB/docs/05_坑位清单.md`。
- 原始设置对照：`flash/scenarios/private/SNB/SNB/docs/09_原始参考实现与当前设置.md`。
- 后处理派生量：`flash/output_pro/docs/how_to_add_custom_variables.md`。
