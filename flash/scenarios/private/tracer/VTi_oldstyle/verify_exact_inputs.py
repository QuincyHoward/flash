"""逐文件核验 exact-clone 输入与旧 runfiles 的一致性。

退出码：0 表示所有可核验文件 PASS；1 表示存在 FAIL；2 表示输入未生成。
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Optional

import exact_builder as eb


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def exact(path: Path, ref: Path) -> bool:
    return path.is_file() and ref.is_file() and sha256(path) == sha256(ref)


def resolve_gen_dir(depth: int, explicit: Optional[Path] = None) -> Path:
    """run_wsl 会把根目录输入收纳到 run_NNNNNN/；默认取最新快照。"""
    if explicit is not None:
        return explicit
    root = eb.input_dir(depth)
    if (root / "flash.par").is_file():
        return root
    runs = sorted(root.glob("run_*"))
    return runs[-1] if runs else root


def verify_depth(depth: int, objdir: Optional[Path] = None,
                 gen_dir: Optional[Path] = None) -> bool:
    src_dir = eb.case_dir(depth)
    gen_dir = resolve_gen_dir(depth, gen_dir)
    if not gen_dir.is_dir():
        print(f"[X] {eb.scene_name(depth)} 未生成: {gen_dir}")
        return False

    rows = []
    ok = True

    def add(name: str, left: Path, right: Path) -> None:
        nonlocal ok
        same = exact(left, right)
        ok &= same
        rows.append((name, sha256(left)[:12] if left.is_file() else "MISSING",
                     sha256(right)[:12] if right.is_file() else "MISSING",
                     "EXACT" if same else "FAIL"))

    add("flash.par", gen_dir / "flash.par", src_dir / "flash.par")
    for name in eb.F90_NAMES:
        add(name, gen_dir / name, src_dir / name)
    for name in eb.CN4_NAMES:
        add(name, gen_dir / name, src_dir / name)
    add(f"setup_params.VTiOld{depth}", eb.REF / f"setup_params.VTiOld{depth}",
        src_dir / "setup_params")

    cfg = gen_dir / "Config"
    expected_cfg = eb.config_text(depth).encode("utf-8")
    cfg_ok = cfg.is_file() and cfg.read_bytes() == expected_cfg
    ok &= cfg_ok
    rows.append(("Config", sha256(cfg)[:12] if cfg.is_file() else "MISSING",
                 "derived-from-setup_params", "DERIVED" if cfg_ok else "FAIL"))

    mk = gen_dir / "Makefile"
    mk_ok = mk.is_file() and mk.read_bytes() == eb.SOURCE_MAKEFILE
    ok &= mk_ok
    rows.append(("Makefile(source)", sha256(mk)[:12] if mk.is_file() else "MISSING",
                 "source-fragment", "DERIVED" if mk_ok else "FAIL"))

    if objdir is not None:
        obj_par = objdir / "flash.par"
        par_ok = exact(obj_par, src_dir / "flash.par")
        ok &= par_ok
        rows.append(("objdir/flash.par", sha256(obj_par)[:12] if obj_par.is_file() else "MISSING",
                     sha256(src_dir / "flash.par")[:12], "EXACT" if par_ok else "FAIL"))
        obj_mk = objdir / "Makefile"
        mk_ref = eb.REF / "Makefile.generated"
        mk2_ok = exact(obj_mk, mk_ref)
        ok &= mk2_ok
        rows.append(("objdir/Makefile", sha256(obj_mk)[:12] if obj_mk.is_file() else "MISSING",
                     sha256(mk_ref)[:12], "EXACT" if mk2_ok else "FAIL"))

    print(f"\n=== {eb.scene_name(depth)} ({depth} um) ===")
    print(f"  generated: {gen_dir}")
    print(f"  reference: {src_dir}")
    print(f"  {'file':<28}{'generated':<14}{'reference':<26}status")
    for row in rows:
        print(f"  {row[0]:<28}{row[1]:<14}{row[2]:<26}{row[3]}")
    print(f"  result: {'PASS' if ok else 'FAIL'}")
    return ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--depth", type=int, choices=(1, 2, 3), default=None)
    ap.add_argument("--objdir", default=None,
                    help="setup 后 objdir 路径；提供时核验 objdir/flash.par 与 Makefile")
    ap.add_argument("--input-dir", default=None,
                    help="显式指定输入目录；默认自动取 flash_input/<scene>/run_* 最新快照")
    args = ap.parse_args()
    depths = (args.depth,) if args.depth else (1, 2, 3)
    objdir = Path(args.objdir) if args.objdir else None
    explicit = Path(args.input_dir) if args.input_dir else None
    results = [verify_depth(d, objdir, explicit) for d in depths]
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
