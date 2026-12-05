from __future__ import annotations

import re
import shutil
from pathlib import Path

from .bootstrap import FAMILY_TEMPLATES
from .radiation_variables import custom_chk_vars, validate_names
from .spec import SceneSpec

EQUATIONS_ROOT = Path(__file__).resolve().parents[1]
VCH_INPUT = EQUATIONS_ROOT / "VCH_ml_de2um_ecl" / "flash_input"


def _set_line(text: str, key: str, value: str) -> str:
    pattern = rf"(?m)^{re.escape(key)}\s*=.*$"
    if re.search(pattern, text):
        return re.sub(pattern, f"{key} = {value}", text, count=1)
    return text.rstrip() + f"\n{key} = {value}\n"


def _append_once(text: str, key: str, value: str) -> str:
    if re.search(rf"(?m)^{re.escape(key)}\s*=", text):
        return _set_line(text, key, value)
    return text.rstrip() + f"\n{key} = {value}\n"


def _render_par(spec: SceneSpec, user_dir: str) -> str:
    text = (spec.source_input_dir / "flash.par").read_text(encoding="utf-8", errors="replace")
    text = text.replace("\r\n", "\n")

    for sp in spec.species:
        text = _set_line(text, f"eos_{sp}EosType", '"eos_gam"')
        text = _append_once(text, f"ms_{sp}Gamma", repr(spec.materials[sp].gamma))
        text = _append_once(text, f"ms_{sp}ZMin", repr(spec.materials[sp].zmin))
    text = _append_once(text, "gammaEle", repr(5.0 / 3.0))

    text = _set_line(text, "sim_sampRadius", repr(spec.depth_um * 1.0e-4))
    text = _set_line(text, "tmax", repr(spec.tmax))
    text = _set_line(text, "checkpointFileIntervalTime", repr(spec.checkpoint_interval_time))
    text = _set_line(text, "checkpointFileIntervalStep", str(spec.checkpoint_interval_step))
    text = _set_line(text, "plotFileIntervalStep", str(spec.plot_interval_step))
    text = _append_once(text, "plotFileIntervalTime", repr(spec.plot_interval_time))
    text = _append_once(text, "ignoreForcedPlot", ".true.")

    text = _set_line(text, "lrefine_max", str(spec.lrefine_level))
    text = _set_line(text, "lrefine_min", str(spec.lrefine_level))
    text = _append_once(text, "lrefine_min_init", str(spec.lrefine_level))
    text = _append_once(text, "nrefs", str(spec.nrefs))

    text = _set_line(text, "rt_mgdNumGroups", str(spec.mgd_groups))
    text = _append_once(text, "useRadTrans", ".true.")
    text = _append_once(text, "useOpacity", ".true.")
    text = _append_once(text, "useHeatexchange", ".true.")
    text = _append_once(text, "useConductivity", ".true.")
    text = _append_once(text, "hx_dtFactor", "1.0e100")
    text = _append_once(text, "rt_dtFactor", "1.0e100")
    text = _append_once(text, "dt_diff_factor", "1.0e100")

    text = text.replace("laserslab_hdf5", f"{spec.scene_name.lower()}_hdf5")
    return text.replace("\r\n", "\n")


def _render_config(spec: SceneSpec) -> str:
    text = (spec.source_input_dir / "Config").read_text(encoding="utf-8", errors="replace")
    text = text.replace("\r\n", "\n")
    marker = "# IDEAL_FAMILY DIAGNOSTIC VARIABLES"
    if marker in text:
        text = text.split(marker, 1)[0]
    vars_ = custom_chk_vars(spec.mgd_groups, with_closure=True)
    validate_names(vars_)
    block = [marker, "# Do not declare rNN: MGD already creates those datasets."]
    for name in vars_:
        block.append(f"VARIABLE {name} TYPE: PER_VOLUME")
    return text.rstrip() + "\n" + "\n".join(block) + "\n"


def _render_scripts(spec: SceneSpec, user_dir: str) -> dict[str, str]:
    repl = {
        "VCH_ml_de2um_ecl": spec.input_subdir,
        "LaserSlab_VCHml_de2um_ecl": spec.sim_name,
        "laserslab_vchml_de2um_ecl.par": spec.par_name,
        "species=cham,shld,samp,tar1,tar2,tar3,tar4,tar6": "species=" + ",".join(spec.species),
        "-maxblocks=4096": f"-maxblocks={spec.maxblocks}",
        "QC": user_dir,
    }
    out = {}
    for name in ("run_flash.sh", "submit_flash.sh"):
        text = (VCH_INPUT / name).read_text(encoding="utf-8", errors="replace")
        for old, new in repl.items():
            text = text.replace(old, new)
        out[name] = text.replace("\r\n", "\n")
    return out


def build_inputs(spec: SceneSpec, user_dir: str = "QC") -> Path:
    dest = EQUATIONS_ROOT / spec.scene_name / "flash_input" / spec.input_subdir
    dest.mkdir(parents=True, exist_ok=True)

    for src in sorted(spec.source_input_dir.iterdir()):
        if src.name in {"flash.par", "Config", "run_flash.sh", "submit_flash.sh"}:
            continue
        if src.is_file():
            shutil.copy2(src, dest / src.name)

    (dest / "flash.par").write_text(_render_par(spec, user_dir), encoding="utf-8", newline="\n")
    (dest / "Config").write_text(_render_config(spec), encoding="utf-8", newline="\n")
    for name, text in _render_scripts(spec, user_dir).items():
        (dest / name).write_text(text, encoding="utf-8", newline="\n")

    for template in sorted(FAMILY_TEMPLATES.glob("*.in")):
        name = template.name[:-3]
        text = template.read_text(encoding="utf-8", errors="replace")
        text = text.replace("@@SIM_NAME@@", spec.sim_name)
        (dest / name).write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")

    return dest


def audit_inputs(spec: SceneSpec, input_dir: Path) -> dict:
    par = (input_dir / "flash.par").read_text(encoding="utf-8", errors="replace")
    cfg = (input_dir / "Config").read_text(encoding="utf-8", errors="replace")
    expected = custom_chk_vars(spec.mgd_groups, with_closure=True)
    missing = [name for name in expected if not re.search(rf"(?m)^VARIABLE\s+{re.escape(name)}\b", cfg)]
    r_declared = [name for name in expected if name.startswith("r") and len(name) == 4]
    return {
        "input_dir": str(input_dir),
        "missing_variables": missing,
        "r_variables_declared": r_declared,
        "all_eos_gam": all(
            re.search(rf"(?m)^eos_{sp}EosType\s*=\s*\"eos_gam\"", par) for sp in spec.species
        ),
        "mgd_groups": bool(re.search(rf"(?m)^rt_mgdNumGroups\s*=\s*{spec.mgd_groups}\b", par)),
        "tmax": bool(re.search(rf"(?m)^tmax\s*=\s*{re.escape(repr(spec.tmax))}", par)),
        "script_lf": all(
            b"\r\n" not in (input_dir / name).read_bytes()
            for name in ("run_flash.sh", "submit_flash.sh")
        ),
    }
