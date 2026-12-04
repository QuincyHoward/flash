# -*- coding: utf-8 -*-
"""逐时间区间、逐位置评分候选能量方程公式。"""
from __future__ import annotations

import argparse
import csv
import itertools
from pathlib import Path

import numpy as np

from amr_cell_state import build_state_cache, load_state_cache
from candidate_fluxes import build_candidates
from closure_config import (DATA_DIR, LASER_CANDIDATES, P_CANDIDATES,
                            QE_CANDIDATES, QR_CANDIDATES,
                            RAD_SRC_CANDIDATES, SAMPLE_STEP_DEFAULT,
                            TIME_CANDIDATES, U_CANDIDATES)


def all_methods() -> list[dict]:
    keys = ["u", "p", "qe", "qr", "laser", "rad", "time"]
    vals = [U_CANDIDATES, P_CANDIDATES, QE_CANDIDATES, QR_CANDIDATES,
            LASER_CANDIDATES, RAD_SRC_CANDIDATES, TIME_CANDIDATES]
    return [dict(zip(keys, v)) for v in itertools.product(*vals)]


def method_name(m: dict) -> str:
    return "_".join(f"{k}{m[k]}" for k in
                    ["u", "p", "qe", "qr", "laser", "rad", "time"])


def pair_indices(state: dict, sample_step: int = 1) -> list[tuple[int, int]]:
    n = len(state["t_ns"]) - 1
    return [(i, i + 1) for i in range(0, n, max(1, sample_step))]


def score_one(state: dict, x: np.ndarray, pairs: list[tuple[int, int]],
              m: dict) -> dict:
    l1, l2, linf, rel, struct = [], [], [], [], []
    for i, j in pairs:
        s0 = {k: v[i] for k, v in state.items()
              if k not in ("t_ns", "x_grid_cm")}
        s1 = {k: v[j] for k, v in state.items()
              if k not in ("t_ns", "x_grid_cm")}
        s0["t_ns"], s1["t_ns"] = state["t_ns"][i], state["t_ns"][j]
        out = build_candidates(s0, s1, m, x)
        r = out["residual"]
        scale = np.maximum(np.abs(out["dudt"]), np.abs(out["divF"]))
        scale = np.maximum(scale, np.abs(out["S"]))
        scale = np.maximum(scale, 1e-30)
        l1.append(np.nanmean(np.abs(r)))
        l2.append(np.sqrt(np.nanmean(r * r)))
        linf.append(np.nanmax(np.abs(r)))
        rel.append(np.nanmedian(np.abs(r) / scale))
        struct.append(np.nanstd(r) / max(np.nanmean(np.abs(r)), 1e-30))
    return {
        "method": method_name(m), **m,
        "L1": float(np.mean(l1)), "L2": float(np.mean(l2)),
        "Linf": float(np.max(linf)), "rel_median": float(np.mean(rel)),
        "structure": float(np.mean(struct)),
    }


def write_best_cell_closure(state: dict, x: np.ndarray, best: dict,
                            out_path: Path) -> None:
    rows = []
    grid_um = x * 1e4
    for i in range(len(state["t_ns"]) - 1):
        s0 = {k: v[i] for k, v in state.items()
              if k not in ("t_ns", "x_grid_cm")}
        s1 = {k: v[i + 1] for k, v in state.items()
              if k not in ("t_ns", "x_grid_cm")}
        s0["t_ns"], s1["t_ns"] = state["t_ns"][i], state["t_ns"][i + 1]
        out = build_candidates(s0, s1, best, x)
        step = max(1, len(grid_um) // 128)
        for k in range(0, len(grid_um), step):
            rows.append({
                "t_ns": s0["t_ns"], "x_um": grid_um[k],
                "dudt": out["dudt"][k], "divF": out["divF"][k],
                "S": out["S"][k], "residual": out["residual"][k],
                "rel": out["rel"][k],
            })
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                        for k, v in r.items()})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild-cache", action="store_true")
    ap.add_argument("--workers", type=int, default=8)  # 仅 cache 阶段使用
    ap.add_argument("--sample-step", type=int, default=SAMPLE_STEP_DEFAULT)
    args = ap.parse_args()

    build_state_cache(workers=args.workers, rebuild=args.rebuild_cache)
    state = load_state_cache()
    x = state["x_grid_cm"]
    pairs = pair_indices(state, args.sample_step)
    methods = all_methods()
    print(f"[score] {len(methods)} methods × {len(pairs)} intervals")

    scores = [score_one(state, x, pairs, m) for m in methods]
    scores.sort(key=lambda r: (r["L2"], r["L1"], r["rel_median"]))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    score_path = DATA_DIR / "method_scores.csv"
    with score_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(scores[0].keys()))
        w.writeheader()
        for r in scores:
            w.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v)
                        for k, v in r.items()})
    best = scores[0]
    print("[best]", best["method"], "L2=", best["L2"],
          "L1=", best["L1"], "rel=", best["rel_median"])
    write_best_cell_closure(state, x, best, DATA_DIR / "cell_closure.csv")
    (DATA_DIR / "best_method.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in best.items()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
