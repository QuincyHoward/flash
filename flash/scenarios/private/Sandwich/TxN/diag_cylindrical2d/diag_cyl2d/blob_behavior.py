"""亮包行为量化：固定色标网格上的背景扣除、连通域检测与跨帧跟踪。

只描述现象（出现、增强、移动、衰减、生命周期），不推断物理来源。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from scipy import ndimage

from . import config, manifest, render

FRAME_FIELDS = ("side", "field", "chk_index", "time_ns", "r_um", "z_um",
                "peak_r_um", "peak_z_um", "peak_value", "peak_residual_dex",
                "area_um2", "integrated_excess")
TRACK_FIELDS = ("track_id", "side", "field", "onset_ns", "onset_chk", "peak_ns",
                "end_ns", "end_chk", "lifetime_ns", "n_frames", "peak_value",
                "peak_r_um", "peak_z_um", "dr_dt_um_per_ns", "dz_dt_um_per_ns",
                "mean_residual_dex", "integrated_excess")


def _grid_step() -> tuple[float, float]:
    dx = 2.0 * config.HALF_X_UM / (config.GRID_NX - 1)
    dy = 2.0 * config.HALF_AXIAL_UM / (config.GRID_NY - 1)
    return dx, dy


def analyze_sample(time_s: float, sample: dict, scales: dict, *, side: str,
                   chk_index: int) -> list[dict]:
    """单帧检测：在固定色标对数网格上返回每行一个候选亮包。"""
    rows: list[dict] = []
    dx, dy = _grid_step()
    x0 = config.BAND_X_UM - config.HALF_X_UM
    y0 = -config.HALF_AXIAL_UM
    for field in config.BLOB_FIELDS:
        scale = scales.get(field)
        if not scale:
            continue
        values = np.asarray(sample[field], dtype=float)
        xx = np.asarray(sample["x_um"], dtype=float)
        yy = np.asarray(sample["y_um"], dtype=float)
        ok = np.isfinite(values) & (values > 0) & np.isfinite(xx) & np.isfinite(yy)
        values, xx, yy = values[ok], xx[ok], yy[ok]
        if values.size < 8:
            continue
        vmin, vmax = float(scale["vmin"]), float(scale["vmax"])
        _gx, _gy, image = render._continuous_grid(xx, yy, values, vmin, vmax)
        log_image = np.log10(np.clip(image, vmin, vmax))
        background = ndimage.gaussian_filter(
            log_image, sigma=config.BLOB_BACKGROUND_SIGMA, mode="nearest")
        residual = log_image - background
        labels, n = ndimage.label(residual > config.BLOB_THRESHOLD_DEX)
        if n == 0:
            continue
        for label_id in range(1, n + 1):
            ys, xs = np.nonzero(labels == label_id)
            area = xs.size * dx * dy
            if area < config.BLOB_MIN_AREA_UM2 or area > config.BLOB_MAX_AREA_UM2:
                continue
            weights = residual[ys, xs]
            total = float(weights.sum())
            r_um = x0 + float(np.average(xs, weights=weights)) * dx
            z_um = y0 + float(np.average(ys, weights=weights)) * dy
            peak_i = int(np.argmax(weights))
            peak_y, peak_x = int(ys[peak_i]), int(xs[peak_i])
            rows.append({
                "side": side, "field": field, "chk_index": chk_index,
                "time_ns": round(time_s * 1.0e9, 6),
                "r_um": round(r_um, 4), "z_um": round(z_um, 4),
                "peak_r_um": round(x0 + peak_x * dx, 4),
                "peak_z_um": round(y0 + peak_y * dy, 4),
                "peak_value": float(image[peak_y, peak_x]),
                "peak_residual_dex": round(float(weights[peak_i]), 4),
                "area_um2": round(area, 4),
                "integrated_excess": round(total * dx * dy, 6),
            })
    return rows


def track(rows: list[dict]) -> tuple[list[dict], dict]:
    """按 (side, field) 分帧分组，最近邻链接成轨迹并汇总生命周期。"""
    raw: list[dict] = []
    groups: dict[tuple[str, str], dict[int, list[dict]]] = {}
    for row in rows:
        groups.setdefault((row["side"], row["field"]), {}).setdefault(
            row["chk_index"], []).append(row)
    for (side, field), frames in sorted(groups.items()):
        active: list[list] = []
        for chk in sorted(frames):
            used: set[int] = set()
            candidates = sorted(frames[chk], key=lambda r: -r["peak_residual_dex"])
            for row in candidates:
                best = None
                best_d = float("inf")
                for entry in active:
                    if entry[0] in used:
                        continue
                    dist = float(np.hypot(row["r_um"] - entry[1]["r_um"],
                                          row["z_um"] - entry[1]["z_um"]))
                    if dist < best_d:
                        best_d, best = dist, entry
                if best is not None and best_d <= config.BLOB_LINK_RADIUS_UM:
                    tid = best[0]
                    best[1] = row
                    used.add(tid)
                    tr = raw[tid]
                    tr["points"].append(row)
                    tr["end_ns"] = row["time_ns"]
                    tr["end_chk"] = chk
                    if row["peak_value"] > tr["peak_value"]:
                        tr["peak_value"] = row["peak_value"]
                        tr["peak_ns"] = row["time_ns"]
                else:
                    tid = len(raw)
                    raw.append({
                        "track_id": tid, "side": side, "field": field,
                        "onset_ns": row["time_ns"], "onset_chk": chk,
                        "peak_ns": row["time_ns"], "end_ns": row["time_ns"],
                        "end_chk": chk, "peak_value": row["peak_value"],
                        "points": [row],
                    })
                    active.append([tid, row, 0])
                    used.add(tid)
            for entry in active:
                if entry[0] not in used:
                    entry[2] += 1
            active = [e for e in active if e[2] <= config.BLOB_MAX_GAP_FRAMES]

    tracks: list[dict] = []
    for item in raw:
        pts = item["points"]
        if len(pts) < config.BLOB_MIN_LIFETIME_FRAMES:
            continue
        times = np.asarray([p["time_ns"] for p in pts], dtype=float)
        rs = np.asarray([p["r_um"] for p in pts], dtype=float)
        zs = np.asarray([p["z_um"] for p in pts], dtype=float)
        dt = float(times[-1] - times[0])
        peak_pt = max(pts, key=lambda p: p["peak_value"])
        tracks.append({
            "track_id": item["track_id"], "side": item["side"], "field": item["field"],
            "onset_ns": item["onset_ns"], "onset_chk": item["onset_chk"],
            "peak_ns": item["peak_ns"], "end_ns": item["end_ns"],
            "end_chk": item["end_chk"], "lifetime_ns": round(dt, 6),
            "n_frames": len(pts), "peak_value": item["peak_value"],
            "peak_r_um": peak_pt["peak_r_um"], "peak_z_um": peak_pt["peak_z_um"],
            "dr_dt_um_per_ns": round(float(rs[-1] - rs[0]) / dt, 4) if dt > 0 else 0.0,
            "dz_dt_um_per_ns": round(float(zs[-1] - zs[0]) / dt, 4) if dt > 0 else 0.0,
            "mean_residual_dex": round(float(np.mean([p["peak_residual_dex"] for p in pts])), 4),
            "integrated_excess": round(float(sum(p["integrated_excess"] for p in pts)), 6),
        })
    summary: dict = {"params": {
        "fields": list(config.BLOB_FIELDS),
        "background_sigma": config.BLOB_BACKGROUND_SIGMA,
        "threshold_dex": config.BLOB_THRESHOLD_DEX,
        "min_area_um2": config.BLOB_MIN_AREA_UM2,
        "max_area_um2": config.BLOB_MAX_AREA_UM2,
        "link_radius_um": config.BLOB_LINK_RADIUS_UM,
        "max_gap_frames": config.BLOB_MAX_GAP_FRAMES,
        "min_lifetime_frames": config.BLOB_MIN_LIFETIME_FRAMES,
    }}
    for side in ("baseline", "refined"):
        side_tracks = [t for t in tracks if t["side"] == side]
        for field in config.BLOB_FIELDS:
            group = [t for t in side_tracks if t["field"] == field]
            summary[f"{side}_{field}"] = {
                "tracks": len(group),
                "onset_ns": [t["onset_ns"] for t in group],
                "lifetime_ns_median": float(np.median([t["lifetime_ns"] for t in group]))
                if group else 0.0,
                "peak_value_median": float(np.median([t["peak_value"] for t in group]))
                if group else 0.0,
                "peak_r_um": [t["peak_r_um"] for t in group],
                "peak_z_um": [t["peak_z_um"] for t in group],
                "drift_abs_um_per_ns_median": float(np.median([
                    np.hypot(t["dr_dt_um_per_ns"], t["dz_dt_um_per_ns"]) for t in group]))
                if group else 0.0,
            }
    return tracks, summary


def write_tables(tracks: list[dict], summary: dict, comparison_root: Path) -> None:
    """串行落盘亮包表格与汇总。"""
    tables = comparison_root / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    manifest.write_json(summary, tables / "blob_summary.json")


def write_markdown(tracks: list[dict], summary: dict, comparison_root: Path,
                   run_id: str) -> Path:
    """现象层面的行为对比摘要；物理来源留作后续 depo 检查。"""
    reports = comparison_root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    lines = [f"# 亮包行为对比（run_id={run_id}）", "",
             "窗口 r∈[100,150] µm、z∈[-12,12] µm；固定对数色标 + 背景扣除 + "
             "连通域 + 最近邻跨帧链接。", "",
             "| side | field | 轨迹数 | 中位寿命 [ns] | 中位峰值 | 中位漂移 [µm/ns] |",
             "|---|---|---:|---:|---:|---:|"]
    for side in ("baseline", "refined"):
        for field in config.BLOB_FIELDS:
            s = summary[f"{side}_{field}"]
            lines.append(
                f"| {side} | {field} | {s['tracks']} | {s['lifetime_ns_median']:.4f} | "
                f"{s['peak_value_median']:.4g} | {s['drift_abs_um_per_ns_median']:.4f} |")
    lines.extend(["", "## 结论边界", "",
                  "以上只描述亮包在窗口内的出现、增强、移动、衰减与生命周期；"
                  "物理来源仍需结合同时间 depo 场与流体演化判断。", ""])
    path = reports / "blob_behavior_comparison.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_csv(rows: list[dict], fields: tuple[str, ...], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
