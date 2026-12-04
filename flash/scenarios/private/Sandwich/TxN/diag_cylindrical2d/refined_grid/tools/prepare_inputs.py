"""生成加密网格输入：从只读 baseline 复制，仅修改 lrefine_max。"""
from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
for _cand in (HERE, *HERE.parents):
    if (_cand / "pyproject.toml").is_file():
        REPO = _cand
        break
else:
    raise RuntimeError("无法定位仓库根")

TXN = REPO / "flash" / "scenarios" / "private" / "Sandwich" / "TxN"
SCENE = "SandwichTxN_cylindrical2d"
SRC = TXN / SCENE / "sim_input_si"
REFINED = TXN / "diag_cylindrical2d" / "refined_grid"
RUN_ID = "950011"
PAR_NAME = "sandwich_txn_cylindrical2d.par"
BASE_LREFINE = 8
BASE_RES = "3.662109e-06"
RES_BY_LEVEL = {8: "3.662109e-06", 9: "1.831055e-06", 10: "9.155273e-07"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_manifest(folder: Path, path: Path) -> None:
    lines = []
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            lines.append(f"{_sha256(f)}  {f.relative_to(folder).as_posix()}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _bump_lrefine(text: str, target: int) -> str:
    lines = []
    new_res = RES_BY_LEVEL[target]
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("lrefine_max"):
            line = re.sub(rf"^(lrefine_max\s*=\s*){BASE_LREFINE}\b", rf"\g<1>{target}", line)
            line = line.replace(BASE_RES, new_res)
        lines.append(line)
    return "".join(lines)


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        raise FileExistsError(f"目标已存在，拒绝覆盖: {dst}")
    dst.mkdir(parents=True)
    for item in sorted(src.iterdir()):
        if item.is_file():
            (dst / item.name).write_bytes(item.read_bytes())


def prepare(run_id: str = RUN_ID, lrefine_max: int = 9) -> dict:
    root = REFINED / "inputs" / run_id
    baseline = root / "baseline"
    refined = root / "sim_input_si"
    if not SRC.is_dir():
        raise FileNotFoundError(f"原始输入目录不存在: {SRC}")
    _copy_tree(SRC, baseline)
    _copy_tree(SRC, refined)

    par = refined / PAR_NAME
    original = par.read_text(encoding="utf-8")
    updated = _bump_lrefine(original, lrefine_max)
    if updated == original:
        raise RuntimeError(f"未找到 lrefine_max = {BASE_LREFINE} 行，拒绝生成")
    par.write_text(updated, encoding="utf-8", newline="\n")

    old_lines = (baseline / PAR_NAME).read_text(encoding="utf-8").splitlines()
    new_lines = updated.splitlines()
    diff = list(difflib.unified_diff(old_lines, new_lines, fromfile="baseline.par",
                                     tofile="refined.par", lineterm=""))
    changed = [line for line in diff
               if (line.startswith("+") and not line.startswith("+++"))
               or (line.startswith("-") and not line.startswith("---"))]
    if len(changed) != 2 or not all("lrefine_max" in line for line in changed):
        raise RuntimeError(f"差异核验失败，改动行: {changed}")

    _write_manifest(baseline, root / "baseline" / "manifest.sha256")
    _write_manifest(refined, root / "manifest.sha256")
    (root / "diff_from_baseline.md").write_text(
        "# 与 baseline 输入的差异\n\n"
        f"场景 `{SCENE}`，run_id `{run_id}`。仅修改 `{PAR_NAME}` 中的一行\n"
        "（同步更新该行注释里的网格分辨率数值，非参数变更）：\n\n"
        "```diff\n" + "\n".join(diff) + "\n```\n\n"
        "结论：`diff` 中只有 2 行变更（一删一增），均为 `lrefine_max` 行；"
        "`maxblocks=8192`、`nblockx/nblocky=12/8`、`tmax=1.6ns`、`dtmax`、"
        "激光与 EOS/AMR 细化区保持不变。\n\n"
        f"风险：`lrefine_max` {BASE_LREFINE}→{lrefine_max} 使目标区理论格数增加，"
        "`maxblocks=8192` 未变，存在 block 不足导致 abort 的风险；本次按用户要求不修改其他参数。\n",
        encoding="utf-8")
    import json
    meta = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "scene": SCENE,
        "run_id": run_id,
        "source": str(SRC),
        "change": f"lrefine_max: {BASE_LREFINE} -> {lrefine_max} (only)",
        "unchanged": ["maxblocks=8192", "nblockx/nblocky=12/8", "tmax=1.6e-9",
                      "dtmax=1e-9", "laser", "EOS", "AMR refine region"],
        "risk": "maxblocks unchanged; more cells in refined region may abort",
    }
    (root / "gen_manifest.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    reg = REFINED / "registry.csv"
    header = ["run_id", "scene", "change", "status", "chk_path", "note"]
    rows = []
    if reg.is_file():
        with reg.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    if not any(r.get("run_id") == run_id for r in rows):
        rows.append({"run_id": run_id, "scene": SCENE,
                     "change": f"lrefine_max {BASE_LREFINE}->{lrefine_max}",
                     "status": "inputs_ready", "chk_path": "", "note": "maxblocks unchanged (risk)"})
        with reg.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=header)
            writer.writeheader()
            writer.writerows(rows)

    notes = REFINED / "notes" / "001_refine_plan.md"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(
        f"# {SCENE} 网格细化升级（run_id={run_id}）\n\n"
        "- 目标：验证原放大图中亮包在更高分辨率下是否仍存在。\n"
        f"- 唯一参数改动：`lrefine_max` {BASE_LREFINE} → {lrefine_max}；其余（含 `maxblocks=8192`）不变。\n"
        "- 风险：细化区理论格数增加，`maxblocks` 不变可能 block 不足 abort；"
        "若发生，先报告并等待确认，不擅自改其他参数。\n"
        "- 提交：nodes=2、ntasks=64（每节点 32 rank，按实测避开 48 rank 过载），tmax=1.6 ns。\n"
        "- 跟踪：提交后单次探针 + 宿主轮询约 30 分钟，仍在运行则退出等待唤醒。\n",
        encoding="utf-8")
    print(f"[prepare] {root}")
    print(f"[prepare] diff lines = {len(changed)} (only lrefine_max)")
    return meta


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", default=RUN_ID)
    ap.add_argument("--lrefine-max", type=int, default=9)
    args = ap.parse_args()
    prepare(args.run_id, args.lrefine_max)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
