# VTi_ideal × output_pro 联合升级计划（文件树重整版）

> 更新状态：已在执行模式下更新本计划文件。  
> 本轮只更新计划文件，不执行后续代码改造、F90 副本收集、HPC 操作或测试。  
> 目标文件：`flash/scenarios/private/tracer/equations/VTi_ideal/plans/outpro_update.md`

---

## 0. 本版重点

本版在原计划基础上重点完成：

1. 重新设计 `output_pro` 与 `VTi_ideal` 的联合升级文件树；
2. 明确“通用能力”和“场景语义”边界；
3. 明确 F90 定义副本与字段注册表的职责；
4. 保留新变量测试、回归验收与 HTML 报告要求。

核心原则：

```text
output_pro   = 通用字段读取、元数据注册、审计与绘图能力
VTi_ideal    = 场景私有字段语义、F90 定义来源、测试样例
field_definitions = 冻结的 F90/Config 审计副本，不是运行输入
```

---

## 1. 历史结论

### 1.1 已完成工作

1. `VTi_ideal` 场景已建立：
   - 家族化共享层：`equations/_ideal_family/`
   - 薄场景：`equations/VTi_ideal/`
   - 输入目录：`flash_input/VTiIdeal2/`
   - 已完成 HPC 4e-10 s 仿真，JobID `4994884`
   - 回收 41 帧 chk：`lasslab_hdf5_chk_0000`–`_0040`

2. 方程核查已完成：
   - EOS 闭合 PASS；
   - 群能量闭合 PASS；
   - 插桩能量账本残差 PASS；
   - 综合诊断状态为 `PASS_WITH_LIMITATION`。

3. 已知限制：
   - `cra/crr/ceu/cla/chx/cox` 在 chk 中为零；
   - `q/s/e/a/d/l` 逐群字段存在但在 FWHM 窗口统计中为零；
   - 需要确认插桩是否真正进入编译后二进制，或是否存在每步重置问题。

4. `output_pro` 底层已经能读取任意字段：
   - `FlashHDF5File.varnames`
   - `read_var/read_dataset`
   - `extract_var`
   - `FlashDataLoader.load()` 遍历 `ff.varnames`

   但缺少场景级字段语义注册表，导致新字段没有单位、说明、公式和 F90 来源定位。

---

## 2. 新计划目标

### 2.1 VTi_ideal 侧

- 集中归档定义新变量的 F90 副本；
- 每个新变量必须记录：
  - `name`
  - `unit`
  - `description`
  - `definition_file`
  - `definition_lines`
  - `definition_snippet`
  - `exported_to_chk`
- 修复累计诊断通道为零、逐群通道为零的问题；
- 为 VTi_ideal 建立字段注册表；
- 使用 4e-10 chk 测试新字段提取与解释。

### 2.2 output_pro 侧

- 默认尝试提取 chk 中任意字段；
- 已注册字段提供单位、描述、来源、公式；
- 未注册字段仍可读取，但标记为 `unregistered`；
- 支持场景级字段注册表；
- 提供字段审计 CLI；
- 保持已有 `DATA_CONFIG` 行为不回归。

---

## 3. 设计原则

### 3.1 output_pro 只放通用能力

`output_pro` 不应知道具体场景变量名。它只提供：

- 任意字段读取；
- 字段注册表机制；
- 场景 registry 发现或显式注入；
- registry-aware 单位、解释、绘图 label；
- 字段审计 CLI；
- registry-aware 派生变量计算。

### 3.2 场景侧负责字段语义

`VTi_ideal` 负责声明：

- 哪些变量是新变量；
- 单位是什么；
- 物理意义是什么；
- 在哪个 F90 文件定义/写入；
- 定义代码段是什么；
- 是否导出到 chk。

### 3.3 生成物与审计副本分离

- `flash_input/VTiIdeal2/` 是可重新生成的工作输入；
- `src/analysis/field_definitions/` 是冻结的审计副本；
- 不得直接修改冻结副本作为物理改动入口；
- 真正物理改动必须回到：
  - `_ideal_family/templates/`
  - `VTi_ideal/spec.py`
  - `_ideal_family/builder.py`

---

## 4. 目标文件树

### 4.1 output_pro 目标树

```text
flash/output_pro/
├── __init__.py                              [MODIFY] 导出 field_registry API
├── README.md                                [MODIFY] 补充字段注册表说明
├── field_registry.py                        [NEW] 通用字段注册表
├── inspect.py                               [NEW] 字段审计 CLI
├── extraction_modes.py                      [KEEP] 任意字段提取模式注册表
├── parallel.py                              [KEEP]
├── plasmapy_bridge.py                       [KEEP]
├── hdf5pro/
│   ├── __init__.py                          [MODIFY] 导出新接口
│   ├── flash_hdf5.py                        [MODIFY] registry-aware 描述/派生计算
│   └── README.md                            [MODIFY]
├── loader/
│   ├── __init__.py                          [KEEP/MODIFY]
│   ├── data_loader.py                       [MODIFY] load(scene/registry), container 元数据
│   └── README.md                            [MODIFY]
├── plotter/
│   ├── __init__.py                          [KEEP]
│   ├── plot_generator.py                    [MODIFY] label 来自 registry
│   ├── plot_style.py                        [KEEP]
│   └── README.md                            [MODIFY]
├── docs/
│   ├── field_registry.md                    [NEW] 注册表设计文档
│   ├── how_to_add_custom_variables.md       [MODIFY] 指向 registry 方案
│   └── api_reference.md                     [MODIFY]
└── test/
    ├── test_field_registry.py               [NEW]
    ├── test_scene_field_registry.py         [NEW]
    ├── test_unknown_field_extraction.py     [NEW]
    └── fixtures/
        └── scene_registry_fixture.py        [NEW] 测试用场景 registry
```

### 4.2 VTi_ideal 目标树

```text
flash/scenarios/private/tracer/equations/VTi_ideal/
├── plans/
│   ├── 20261204_214059_plan_VTi_ideal理想气体辐射场景与超算短测.md
│   ├── outpro_update.md                     [UPDATE] 本计划文件
│   └── <timestamp>_joint_upgrade_report.md   [FUTURE] 执行总结
├── VTi_ideal.py                             [KEEP] 薄入口
├── spec.py                                  [KEEP] 场景规格
├── scene.json                               [KEEP] 场景发现
├── __init__.py                              [KEEP]
├── flash_input/
│   └── VTiIdeal2/                           [GENERATED] 工作输入，不手工长期维护
│       ├── flash.par
│       ├── Config
│       ├── run_flash.sh
│       ├── submit_flash.sh
│       ├── RadTrans.F90
│       ├── Driver_evolveFlash.F90
│       ├── Driver_sourceTerms.F90
│       ├── Simulation_adjustEvolution.F90
│       ├── *.cn4
│       ├── hpc_snapshot/                   [DATA] HPC 输入快照
│       └── ...
├── flash_output/                            [DATA] 41 帧 chk、flash_run.log
├── reports/                                 [DATA] HTML 报告
├── plots/                                   [DATA]
└── src/
    └── analysis/
        ├── field_registry.py                [NEW] VTi_ideal 字段注册表
        ├── fields.md                        [NEW] 人类可读字段说明
        ├── test_field_extraction.py         [NEW] 使用真实 chk 的字段提取测试
        └── field_definitions/               [NEW] F90 定义审计副本
            ├── F90/
            │   ├── Driver_evolveFlash.F90
            │   ├── Driver_sourceTerms.F90
            │   ├── RadTrans.F90
            │   └── Simulation_adjustEvolution.F90
            ├── Config_snapshot/
            │   └── Config
            ├── manifest.json                [NEW] 字段到 F90/代码段的映射
            └── README.md                    [NEW] 副本用途与维护说明
```

### 4.3 文件树解释

| 路径 | 角色 | 是否手工维护 |
|---|---|---|
| `flash/output_pro/` | 通用后处理库 | 是 |
| `equations/_ideal_family/` | 多场景共享 builder/runner/validation | 是 |
| `VTi_ideal/spec.py` | VTiIdeal2 场景规格 | 是 |
| `VTi_ideal/flash_input/VTiIdeal2/` | 可重新生成的运行输入 | 否 |
| `VTi_ideal/flash_output/` | chk 与日志 | 否 |
| `VTi_ideal/src/analysis/field_registry.py` | 场景字段语义 | 是 |
| `VTi_ideal/src/analysis/field_definitions/` | F90 定义冻结副本 | 否，复制后只读 |
| `VTi_ideal/reports/` | HTML/MD 报告 | 否，生成物 |

---

## 5. 各模块职责

### 5.1 `output_pro/field_registry.py`

提供：

```python
FieldSpec
FieldRegistry
register_fields(fields, scene=None, overwrite=False)
get(name, scene=None)
explain(name, scene=None)
list_fields(scene=None)
discover_scene_registry(scene_name)
```

设计约束：

- 不改全局 `DATA_CONFIG`;
- 场景字段 overlay 注册；
- 同名冲突默认拒绝；
- 未注册字段仍可读；
- 支持显式 registry 对象、模块路径或 scene alias。

### 5.2 `output_pro/inspect.py`

提供 CLI：

```bash
python -m flash.output_pro.inspect <chk> --list-fields
python -m flash.output_pro.inspect <chk> --explain q01 --scene VTi_ideal
python -m flash.output_pro.inspect <chk> --audit --scene VTi_ideal
```

审计内容：

- 字段总数；
- 已注册字段；
- 未注册字段；
- 注册但 chk 缺失；
- `definition_file` 缺失；
- `definition_snippet` 为空；
- `exported_to_chk=False` 的字段。

### 5.3 `loader/data_loader.py`

`FlashDataContainer` 增加：

```python
field_meta
unknown_fields
explain(varname)
```

`FlashDataLoader.load()` 增加：

```python
scene=None
field_registry=None
allow_unknown=True
strict_unknown=False
```

保留行为：

- 仍遍历 `ff.varnames` 读取所有字段；
- 未知字段默认不阻断；
- 只增强 metadata。

### 5.4 `plotter/plot_generator.py`

- label 优先使用 `FieldSpec`;
- 未注册字段 label：`varname [unregistered]`;
- `plot_all(include_unknown=False)`;
- 显式 `plot("q01")` 仍可绘制。

### 5.5 `hdf5pro/flash_hdf5.py`

- `DataCalculator(data_dict, registry=None)`;
- 保留旧 DATA_CONFIG 派生；
- 支持场景 derived 字段；
- 增加 `describe_field()` 辅助接口。

---

## 6. VTi_ideal 场景字段注册表

文件：

```text
src/analysis/field_registry.py
```

导出：

```python
SCENE_NAME = "VTi_ideal"
FIELDS = [...]
```

字段必须覆盖：

```text
q01..q10
s01..s10
e01..e10
a01..a10
d01..d10
l01..l10
eu0 cto cot chy cra cdf cso
cla chx cox
ceu cii crr
fxm fxe
fxr（exported_to_chk=False）
```

`r001..r010` 标注为 FLASH MGD 内置，不归入场景 F90 副本。

---

## 7. F90 定义副本与 manifest

来源：

```text
flash_input/VTiIdeal2/
```

复制到：

```text
src/analysis/field_definitions/F90/
```

必须复制：

```text
Driver_evolveFlash.F90
Driver_sourceTerms.F90
RadTrans.F90
Simulation_adjustEvolution.F90
```

另存：

```text
Config_snapshot/Config
```

`manifest.json` 每条字段记录：

```json
{
  "name": "q01",
  "category": "instrumentation",
  "unit": "erg/cm^2/s",
  "defined_in_config": "Config:223",
  "definition_file": "F90/RadTrans.F90",
  "definition_lines": "483-490,569-575",
  "definition_snippet": "...",
  "exported_to_chk": true,
  "scene": "VTi_ideal"
}
```

特殊字段：

```text
fxr: exported_to_chk=false, diagnostic placeholder only
```

---

## 8. 插桩可信度修复

在执行 output_pro 升级前，先处理已知问题：

1. 累计诊断通道为零：
   - 检查 `ecl_init()` 是否每步重置；
   - 改为仅初始化阶段重置；
   - 强制 setup + make；
   - 短测确认 `cra/crr/ceu/cla/chx/cox` 非零。

2. 逐群 q/s/e/a/d/l 为零：
   - 检查覆盖件是否进入编译；
   - 清理 objdir 后重新 setup + make；
   - 短测确认至少部分通道非零。

若修复后仍为零，保留字段注册表能力，但在报告中明确限制。

---

## 9. 新变量测试

测试数据：

```text
flash_output/lasslab_hdf5_chk_0040
```

测试项：

1. `FlashDataLoader(chk, scene="VTi_ideal").load()` 可读 `q01/mgdc/eu0`；
2. `container.explain("q01")` 返回 `RadTrans.F90` 与代码片段；
3. `container.unit("mgdc") == "erg/cm^3/s"`;
4. `extract_var("q01", mode="h5py")` 成功；
5. `plotter.plot("q01")` 使用 registry label；
6. 派生字段：
   - `q_sum`
   - `s_sum`
   - `rad_accel_x`
7. `inspect --audit` 通过。

要求：

- 所有派生量先逐格计算，再平均；
- 不允许先平均后派生。

---

## 10. 回归与验收

命令：

```bash
python -m pytest flash/output_pro -q --ignore=flash/output_pro/PlasmaPy
```

新增测试：

```text
flash/output_pro/test/test_field_registry.py
flash/output_pro/test/test_scene_field_registry.py
flash/output_pro/test/test_unknown_field_extraction.py
flash/scenarios/private/tracer/equations/VTi_ideal/src/analysis/test_field_extraction.py
```

验收：

1. `outpro_update.md` 已更新；
2. F90 副本目录已建立；
3. field registry 覆盖全部新变量；
4. 每个字段均有 F90 文件名、行号、代码片段；
5. output_pro 能读取、解释、绘制新字段；
6. 场景派生字段可计算；
7. inspect audit 可发现未解释字段；
8. 原 output_pro 测试不回归；
9. 新测试全部通过；
10. HTML 报告已生成。

---

## 11. 执行顺序

1. 将本计划写入 `plans/outpro_update.md`；
2. 创建 `field_definitions/` 并复制 F90/Config；
3. 生成 `manifest.json` 与 `README.md`;
4. 修复插桩可信度并短测；
5. 新增 `output_pro/field_registry.py`;
6. 改造 loader/container；
7. 改造 plotter；
8. 改造 DataCalculator；
9. 新增 inspect CLI；
10. 编写 VTi_ideal field registry；
11. 使用 4e-10 chk 执行新变量测试；
12. 全量回归；
13. 生成 HTML 验证报告。

---

## 12. 风险与控制

| 风险 | 控制 |
|---|---|
| 场景字段污染全局 `DATA_CONFIG` | 使用 overlay registry |
| 同名变量冲突 | 默认拒绝覆盖 |
| F90 定义片段过时 | 同时保存文件名、行号、代码字符串 |
| `fxr` 误导 | 标注 `exported_to_chk=False` |
| yt 不识别新字段 | 默认 h5py，yt 失败明确提示 |
| `plot_all` 图太多 | `include_unknown=False` |
| 派生公式不安全 | 无 builtins eval；复杂公式走 `calc_func` |
| 插桩字段仍为零 | 强制重编并重跑短测 |
| 生成输入与冻结副本混淆 | 明确 `flash_input/` 为生成物，`field_definitions/` 为只读审计副本 |
