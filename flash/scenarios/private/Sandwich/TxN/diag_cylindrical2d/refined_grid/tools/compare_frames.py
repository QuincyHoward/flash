"""baseline/refined 同口径对比：并排逐帧图、指标时间序列与结论摘要。"""
from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve()
DIAG_ROOT = HERE.parents[2]
import sys  # noqa: E402

if str(DIAG_ROOT) not in sys.path:
    sys.path.insert(0, str(DIAG_ROOT))

REPO = None
for _cand in (HERE, *HERE.parents):
    if (_cand / "pyproject.toml").is_file():
        REPO = _cand
        break
if REPO is None:
    raise RuntimeError("无法定位仓库根")


def _resolve(value: str | Path) -> Path:
    """配置中的仓库根相对路径统一解析为绝对路径。"""
    path = Path(value)
    return path if path.is_absolute() else REPO / path

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from diag_cyl2d import blob_behavior, config as cfgmod  # noqa: E402
from diag_cyl2d import extract, manifest, report, verify, video  # noqa: E402
from diag_cyl2d.paths import chk_paths  # noqa: E402

REFINED = HERE.parents[1]
SCENE = "SandwichTxN_cylindrical2d"


def _representative(n: int) -> list[int]:
    return sorted(set(i for i in (0, 20, 40, 80, 120, n - 1) if 0 <= i < n))


def _copy_scales(baseline_root: Path, refined_root: Path) -> None:
    src = baseline_root / "tables" / "color_scales.json"
    if not src.is_file():
        return
    dst = refined_root / "tables" / "color_scales.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(src.read_bytes())
    print(f"[compare] 复用 baseline 固定色标 -> {dst}")


def _prepare_side(side_cfg: dict, scene: str, workers: int) -> Path:
    output_root = _resolve(side_cfg["output_root"])
    chk_dir = _resolve(side_cfg["chk_dir"])
    if side_cfg.get("extract", True):
        extract.run_frames(chk_root=chk_dir, scenes=(scene,),
                           output_root=output_root, workers=workers)
        video.encode_all(scenes=(scene,), output_root=output_root, workers=2)
        verify.verify(chk_root=chk_dir, scenes=(scene,), output_root=output_root)
        report.write_report(scenes=(scene,), output_root=output_root,
                            title=f"{scene} 亮包逐帧诊断",
                            source_note=f"chk 来源: {chk_dir}")
    return output_root


def _metric_job(job: tuple[str, int, str, dict]) -> tuple[list[dict], list[dict]]:
    key, idx, chk_str, scales = job
    time_s, sample = extract.sample_frame(Path(chk_str))
    rows = []
    for field in cfgmod.FIELDS:
        values = np.asarray(sample[field], dtype=float)
        values = values[np.isfinite(values) & (values > 0)]
        rows.append({
            "side": key, "chk_index": idx, "time_ns": f"{time_s * 1e9:.6f}",
            "field": field, "count": values.size,
            "median": float(np.median(values)) if values.size else float("nan"),
            "p95": float(np.percentile(values, 95)) if values.size else float("nan"),
            "max": float(np.max(values)) if values.size else float("nan"),
        })
    blob_rows = blob_behavior.analyze_sample(
        time_s, sample, scales, side=key, chk_index=idx)
    return rows, blob_rows


def _metrics(cfg: dict, scene: str, indices: list[int], stride: int,
             workers: int = 4, scales: dict | None = None) -> tuple[list[dict], list[dict]]:
    scales = scales or {}
    files = {key: chk_paths(scene, 0, _resolve(cfg[key]["chk_dir"]))
             for key in ("baseline", "refined")}
    n = min(len(v) for v in files.values())
    selected = sorted(set(indices) | set(range(0, n, stride)))
    jobs = [(key, idx, str(path_list[idx]), scales)
            for idx in selected if idx < n
            for key, path_list in files.items()]
    rows: list[dict] = []
    blob_rows: list[dict] = []
    if workers <= 1:
        for job in jobs:
            metric_rows, detected = _metric_job(job)
            rows.extend(metric_rows)
            blob_rows.extend(detected)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_metric_job, job) for job in jobs]
            for future in as_completed(futures):
                metric_rows, detected = future.result()
                rows.extend(metric_rows)
                blob_rows.extend(detected)
    rows.sort(key=lambda r: (r["chk_index"], r["side"], cfgmod.FIELDS.index(r["field"])))
    blob_rows.sort(key=lambda r: (r["side"], r["field"], r["chk_index"]))
    return rows, blob_rows


def _side_by_side(cfg: dict, base_root: Path, ref_root: Path, scene: str,
                  indices: list[int], out_dir: Path) -> int:
    total = 0
    for field in cfgmod.FIELDS:
        folder = out_dir / field
        folder.mkdir(parents=True, exist_ok=True)
        for idx in indices:
            left = base_root / "frames" / scene / field / f"chk{idx:04d}.png"
            right = ref_root / "frames" / scene / field / f"chk{idx:04d}.png"
            if not (left.is_file() and right.is_file()):
                continue
            with Image.open(left) as a, Image.open(right) as b:
                a = a.convert("RGB")
                b = b.convert("RGB")
                if b.size != a.size:
                    b = b.resize(a.size)
                canvas = Image.new("RGB", (a.width * 2, a.height), "white")
                canvas.paste(a, (0, 0))
                canvas.paste(b, (a.width, 0))
                draw = ImageDraw.Draw(canvas)
                draw.text((8, 8), "baseline", fill="white")
                draw.text((a.width + 8, 8), "refined", fill="white")
                canvas.save(folder / f"chk{idx:04d}.png", dpi=(150, 150))
            total += 1
    return total


def run(cfg_path: Path, workers: int = 4, stride: int = 8) -> dict:
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    scene = cfg.get("scene", SCENE)
    run_id = cfg.get("run_id", "950010")
    comparison_root = _resolve(cfg["comparison_root"])
    comparison_root.mkdir(parents=True, exist_ok=True)
    base_root = _prepare_side(cfg["baseline"], scene, workers)
    _copy_scales(base_root, _resolve(cfg["refined"]["output_root"]))
    ref_root = _prepare_side(cfg["refined"], scene, workers)

    n_ref = len(chk_paths(scene, 0, _resolve(cfg["refined"]["chk_dir"])))
    reps = _representative(n_ref)
    scale_path = base_root / "tables" / "color_scales.json"
    scales = json.loads(scale_path.read_text(encoding="utf-8")) if scale_path.is_file() else {}
    rows, blob_rows = _metrics(cfg, scene, reps, stride, workers, scales)
    tables = comparison_root / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    with (tables / "metrics.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["side", "chk_index", "time_ns", "field",
                                                "count", "median", "p95", "max"])
        writer.writeheader()
        writer.writerows(rows)
    blob_behavior.write_csv(blob_rows, blob_behavior.FRAME_FIELDS, tables / "blob_frames.csv")
    tracks, blob_summary = blob_behavior.track(blob_rows)
    blob_behavior.write_csv(tracks, blob_behavior.TRACK_FIELDS, tables / "blob_tracks.csv")
    blob_behavior.write_tables(tracks, blob_summary, comparison_root)
    behavior_md = blob_behavior.write_markdown(tracks, blob_summary, comparison_root, run_id)
    n_pairs = _side_by_side(cfg, base_root, ref_root, scene, reps,
                            comparison_root / "side_by_side")
    summary = {
        "run_id": run_id, "scene": scene,
        "baseline_chk": cfg["baseline"]["chk_dir"], "refined_chk": cfg["refined"]["chk_dir"],
        "representative_chk": reps, "metric_rows": len(rows), "side_by_side_png": n_pairs,
        "blob_frames": len(blob_rows), "blob_tracks": len(tracks),
        "behavior_report": str(behavior_md),
        "selftest": bool(cfg.get("selftest", False)),
    }
    manifest.write_json(summary, comparison_root / "comparison_summary.json")
    (comparison_root / "comparison_report.md").write_text(
        f"# {scene} 加密网格对比（run_id={run_id}）\n\n"
        f"- baseline chk: `{summary['baseline_chk']}`\n"
        f"- refined chk: `{summary['refined_chk']}`\n"
        f"- 代表帧: {reps}\n"
        f"- 并排图: {n_pairs} 张；指标记录: {len(rows)} 条\n"
        f"- 自测模式: {summary['selftest']}\n\n"
        "结论边界：仅比较同一窗口 r∈[100,150] µm、z∈[-12,12] µm 内逐格派生量的图像与分布指标；"
        "亮包物理来源仍需结合 depo 与流体演化判断。\n",
        encoding="utf-8")
    print(f"[compare] pairs={n_pairs} metrics={len(rows)} -> {comparison_root}")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(REFINED / "analysis" / "950010" / "config.json"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--stride", type=int, default=8)
    args = ap.parse_args()
    run(Path(args.config), args.workers, args.stride)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
