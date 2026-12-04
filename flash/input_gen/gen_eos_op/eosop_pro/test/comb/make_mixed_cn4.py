#!/usr/bin/env python3
"""生成人工强制混合 cn4：先按 Ti 网格重生成 CH，再交换 10 群辐射块。

用法：
    python make_mixed_cn4.py

产物：
    CH-QC-1-001_rTi.cn4
    Ti-BADGER-TOPS_rCH.cn4
    generated/CH-QC-1-001_TiGrid.cn4
    validation_report.txt
"""

from __future__ import annotations

import json
import math
import shutil
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
GEN_EOS_OP = SCRIPT_DIR.parents[2]
IONMIX_RUN = GEN_EOS_OP / "ionmix" / "ionmix_run"

for _path in (GEN_EOS_OP, IONMIX_RUN):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from eosop_pro.convert.cn4_write import write_cn4
from eosop_pro.parsers.cn4_io import BLOCK_SPEC, OPACITY_SPEC, load_cn4
from gen_hohlraum10 import GRUPBD_10G, _base_params
from ionmix_core import IONMIXInputGen

DATA_DIR = SCRIPT_DIR / "data"
GENERATED_DIR = SCRIPT_DIR / "generated"
SRC_CH = DATA_DIR / "CH-QC-1-001.cn4"
SRC_TI = DATA_DIR / "Ti-BADGER-TOPS.cn4"
REGEN_CH = GENERATED_DIR / "CH-QC-1-001_TiGrid.cn4"
OUT_CH_RTI = SCRIPT_DIR / "CH-QC-1-001_rTi.cn4"
OUT_TI_RCH = SCRIPT_DIR / "Ti-BADGER-TOPS_rCH.cn4"
REPORT = SCRIPT_DIR / "validation_report.txt"

NTEMP = 61
NDENS = 71
NGRUPS = 10
T_START = 0.1
T_END = 1.0e5
NION_START = 1.0e16
NION_END = 1.0e23
REL_TOL = 1.0e-6
ABS_TOL = 1.0e-9
# IONMIX 内部按浮点累加生成网格，重生成 CH 与 Ti 表存在约 6e-5 的
# 相对舍入漂移；轴比较使用此容差，数据块比较仍用 REL_TOL。
GRID_REL_TOL = 1.0e-4
GRID_ABS_TOL = 1.0e-9
# 跨尾数风格写出时，dotted(7 位有效数字) -> leading0(6 位有效数字)
# 会引入约 5e-6 的相对舍入；辐射块回读比较使用此容差。
CROSS_STYLE_REL_TOL = 1.0e-5
CROSS_STYLE_ABS_TOL = 1.0e-12

LOG: list[str] = []


def log(message: str) -> None:
    print(message)
    LOG.append(message)


def flush_report() -> None:
    REPORT.write_text("\n".join(LOG) + "\n", encoding="utf-8")


def check_close(name: str, left: list[float], right: list[float], *,
                rel_tol: float = REL_TOL, abs_tol: float = ABS_TOL) -> None:
    if len(left) != len(right):
        raise ValueError(f"{name}: 长度不一致 {len(left)} != {len(right)}")
    bad = []
    worst = 0.0
    worst_rel = 0.0
    nan_pairs = 0
    for i, (a, b) in enumerate(zip(left, right), 1):
        a_nan, b_nan = math.isnan(a), math.isnan(b)
        if a_nan or b_nan:
            if a_nan and b_nan:
                nan_pairs += 1
                continue
            bad.append((i, a, b, float("nan")))
            continue
        diff = abs(a - b)
        worst = max(worst, diff)
        worst_rel = max(worst_rel, diff / max(abs(b), abs_tol))
        if not math.isclose(a, b, rel_tol=rel_tol, abs_tol=abs_tol):
            bad.append((i, a, b, diff))
    if bad:
        preview = "; ".join(
            f"[{i}] {a:.9g} vs {b:.9g} (diff={d:.3g})"
            for i, a, b, d in bad[:5]
        )
        raise ValueError(f"{name}: {len(bad)} 点不一致；首几项: {preview}")
    suffix = f"，NaN 对 NaN {nan_pairs} 点" if nan_pairs else ""
    log(f"[PASS] {name}: {len(left)} 点一致，最大绝对差 {worst:.3g}，"
        f"最大相对差 {worst_rel:.3e}{suffix}")


def check_int(name: str, actual: int, expected: int) -> None:
    if actual != expected:
        raise ValueError(f"{name}: {actual} != {expected}")
    log(f"[PASS] {name}: {actual}")


def build_ch_params() -> dict:
    params = _base_params("CH Ti-grid 10群 (人工混合源表)")
    params.update({
        "ngases": 2,
        "izgas": {1: 6, 2: 1},
        "atomwt": {1: 12.011, 2: 1.008},
        "fracsp": {1: 0.5, 2: 0.5},
        "ntemp": NTEMP,
        "dlgtmp": 0.1,
        "tplsma": {1: T_START},
        "ndens": NDENS,
        "dlgden": 0.1,
        "densnn": NION_START,
        "grupbd": list(GRUPBD_10G),
    })
    params.setdefault("isw", {})[21] = 1
    return params


def validate_ti_grid(table, label: str) -> None:
    check_int(f"{label}.ntemp", table.ntemp, NTEMP)
    check_int(f"{label}.ndens", table.ndens, NDENS)
    check_int(f"{label}.ngrups", table.ngrups, NGRUPS)
    check_close(f"{label}.temperature endpoints",
                [table.temperature[0], table.temperature[-1]],
                [T_START, T_END],
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)
    check_close(f"{label}.density endpoints",
                [table.density[0], table.density[-1]],
                [NION_START, NION_END],
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)
    # 群边界在输出中会被辐射供体替换；这里只确认重生成 CH 的群数与边界名义一致。
    check_close(f"{label}.group_bounds", table.group_bounds, GRUPBD_10G,
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)


def ensure_regenerated_ch() -> object:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    if REGEN_CH.is_file():
        try:
            existing = load_cn4(REGEN_CH)
            validate_ti_grid(existing, "existing regenerated CH")
            log(f"[SKIP] 复用已有重生成 CH: {REGEN_CH}")
            return existing
        except Exception as exc:
            log(f"[WARN] 已有重生成 CH 校验失败，将重新生成: {exc}")

    params = build_ch_params()
    log("[INFO] IONMIX 生成参数:")
    log(json.dumps(params, ensure_ascii=False, indent=2, default=str))
    generated = IONMIXInputGen().run_single(params, str(GENERATED_DIR))
    if not generated or not Path(generated).is_file() or Path(generated).stat().st_size == 0:
        raise RuntimeError(f"IONMIX 未产出有效 cn4: {generated!r}")
    log(f"[INFO] IONMIX 原始产物: {generated}")
    shutil.copy2(generated, REGEN_CH)
    table = load_cn4(REGEN_CH)
    validate_ti_grid(table, "regenerated CH")
    return table


def verify_compat(ch, ti) -> None:
    check_int("CH.ntemp", ch.ntemp, NTEMP)
    check_int("Ti.ntemp", ti.ntemp, NTEMP)
    check_int("CH.ndens", ch.ndens, NDENS)
    check_int("Ti.ndens", ti.ndens, NDENS)
    check_int("CH.ngrups", ch.ngrups, NGRUPS)
    check_int("Ti.ngrups", ti.ngrups, NGRUPS)
    t_rel = max(abs(a / b - 1.0) for a, b in zip(ch.temperature, ti.temperature))
    n_rel = max(abs(a / b - 1.0) for a, b in zip(ch.density, ti.density))
    log(f"[INFO] 网格相对漂移(重生成 CH vs Ti): Te={t_rel:.3e}, nion={n_rel:.3e}")
    log(f"[INFO] 容差: 网格 rel={GRID_REL_TOL:.1e}, 同源数据块 rel={REL_TOL:.1e}, "
        f"跨风格辐射块 rel={CROSS_STYLE_REL_TOL:.1e}")
    check_close("CH vs Ti temperature grid", ch.temperature, ti.temperature,
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)
    check_close("CH vs Ti density grid", ch.density, ti.density,
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)
    check_close("CH vs Ti group_bounds (nominal)", ch.group_bounds, ti.group_bounds,
                rel_tol=GRID_REL_TOL, abs_tol=GRID_ABS_TOL)


def merged_table(eos_src, rad_src, out_path: Path, note: str):
    notes = list(eos_src.notes)
    notes.append(note)
    notes.append(f"radiation donor: {Path(rad_src.filepath).name}")
    return replace(
        eos_src,
        filepath=str(out_path),
        ntemp=eos_src.ntemp,
        ndens=eos_src.ndens,
        ngrups=rad_src.ngrups,
        ngases=eos_src.ngases,
        izgas=list(eos_src.izgas),
        fracsp=list(eos_src.fracsp),
        atomwt=list(eos_src.atomwt) if eos_src.atomwt is not None else None,
        temperature=list(eos_src.temperature),
        density=list(eos_src.density),
        fields2d={k: list(v) for k, v in eos_src.fields2d.items()},
        group_bounds=list(rad_src.group_bounds),
        opacities={k: list(v) for k, v in rad_src.opacities.items()},
        header_raw=list(eos_src.header_raw[:3]),
        data_raw=None,
        notes=notes,
    )


def validate_output(path: Path, eos_src, rad_src) -> None:
    out = load_cn4(path)
    check_int(f"{path.name}.n_numbers_seen", out.n_numbers_seen, out.n_numbers_expected)
    check_int(f"{path.name}.ntemp", out.ntemp, eos_src.ntemp)
    check_int(f"{path.name}.ndens", out.ndens, eos_src.ndens)
    check_int(f"{path.name}.ngrups", out.ngrups, rad_src.ngrups)

    for idx, line in enumerate(out.header_raw[:3], 1):
        expected = eos_src.header_raw[idx - 1]
        if line != expected:
            raise ValueError(f"{path.name}: header line {idx} 不一致: {line!r} != {expected!r}")
    log(f"[PASS] {path.name}: 头部前 3 行跟随 EOS 供体")

    log(f"[INFO] {path.name}: 数值比较容差 rel={CROSS_STYLE_REL_TOL:.1e} "
        "(统一 leading0 写出，跨源尾数精度按 6 位有效数字比较)")
    check_close(f"{path.name}.temperature", out.temperature, eos_src.temperature,
                rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    check_close(f"{path.name}.density", out.density, eos_src.density,
                rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    check_close(f"{path.name}.izgas", [float(x) for x in out.izgas],
                [float(x) for x in eos_src.izgas],
                rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    check_close(f"{path.name}.fracsp", out.fracsp, eos_src.fracsp,
                rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    for attr, _label, _unit, _src in BLOCK_SPEC:
        check_close(f"{path.name}.EOS.{attr}", out.fields2d[attr], eos_src.fields2d[attr],
                    rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    check_close(f"{path.name}.group_bounds", out.group_bounds, rad_src.group_bounds,
                rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)
    for attr, _label, _unit, _src in OPACITY_SPEC:
        check_close(f"{path.name}.opacity.{attr}", out.opacities[attr], rad_src.opacities[attr],
                    rel_tol=CROSS_STYLE_REL_TOL, abs_tol=CROSS_STYLE_ABS_TOL)


def main() -> None:
    started = datetime.now(timezone.utc)
    log(f"[INFO] 开始时间(UTC): {started.isoformat()}")
    for path in (SRC_CH, SRC_TI):
        if not path.is_file():
            raise FileNotFoundError(path)
        log(f"[INFO] 源文件: {path} ({path.stat().st_size:,} bytes)")

    regen_ch = ensure_regenerated_ch()
    ti = load_cn4(SRC_TI)
    validate_ti_grid(ti, "Ti source")
    log(f"[INFO] 重生成 CH 产物: {REGEN_CH} ({REGEN_CH.stat().st_size:,} bytes)")
    log(f"[INFO] Ti 源文件: {SRC_TI} ({SRC_TI.stat().st_size:,} bytes)")
    verify_compat(regen_ch, ti)

    ch_r_ti = merged_table(
        regen_ch, ti, OUT_CH_RTI,
        "人工强制混合：EOS 取重生成 CH，辐射分群取 Ti")
    ti_r_ch = merged_table(
        ti, regen_ch, OUT_TI_RCH,
        "人工强制混合：EOS 取 Ti，辐射分群取重生成 CH")

    # dotted 风格对负值会写出 13 列 token，破坏 4e12.6 定宽解析；
    # 统一用 leading0，保证两个产物都能被 load_cn4 正确回读。
    for table, path in ((ch_r_ti, OUT_CH_RTI), (ti_r_ch, OUT_TI_RCH)):
        written = write_cn4(table, path, verbatim=False, mantissa_style="leading0")
        log(f"[INFO] 写出: {written} ({written.stat().st_size:,} bytes)")

    validate_output(OUT_CH_RTI, regen_ch, ti)
    validate_output(OUT_TI_RCH, ti, regen_ch)

    elapsed = datetime.now(timezone.utc) - started
    log(f"[INFO] 结束时间(UTC): {datetime.now(timezone.utc).isoformat()}")
    log(f"[INFO] 耗时: {elapsed}")
    log("[PASS] 两个 cn4 均已生成并通过 load_cn4 回读校验")
    flush_report()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log(f"[FAIL] {type(exc).__name__}: {exc}")
        flush_report()
        raise
