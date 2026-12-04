#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLASH 4.8 ed_laser3Din2DwedgeAngle(3D-in-2D 楔角)几何与光线追迹可视化.

源码依据(FLASH4.8):
  Laser/EnergyDeposition_init.F90:119,252-257,345-347
  Laser/LaserRaysCreate/ed_createRays2DCyl3D.F90:16-43,874-881
  Laser/LaserRayTrace/CellAverage/ed_traceBlockRays2DCyl3D.F90:265-267,497-508,743-758
  Laser/LaserRayTrace/CellAverage/ed_traceRays2DCyl3D.F90:238-240,285-288

核心事实(见 HTML 说明):
  楔角只用于构造楔形边界 y=+-tan(theta/2)*R 与光线撞壁时的速度旋转;
  它不进入 rayPower 与 depo 的幅度公式, 不改变总沉积能量。

用法:
  python plot_wedge_3d.py
  python plot_wedge_3d.py --theta 0.1 --exaggerated 20 --out <dir>
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

UM = 1e4  # cm -> um
R_DOMAIN = 900.0   # um, R 域边界 (xmax=0.09 cm)
Z_HALF = 450.0     # um, z 域半宽
N_RAY = 24         # 演示光线数


def wedge_slope(theta_deg: float) -> float:
    """源码 wedgeSlope = tan(theta/2), theta 已转弧度."""
    return math.tan(math.radians(theta_deg) * 0.5)


def reflect_velocity(vx: float, vy: float, theta_deg: float, upper: bool):
    """按 ed_traceBlockRays2DCyl3D.F90:743-758 的速度旋转(Fortran 顺序).

    upper=True  -> 撞上楔壁 y=+slope*R
    upper=False -> 撞下楔壁 y=-slope*R
    """
    c = math.cos(math.radians(theta_deg))
    s = math.sin(math.radians(theta_deg))
    if upper:
        # velX = velX*c - velY*s ; velY = velX*s + velY*c  (velX 已更新)
        vx_new = vx * c - vy * s
        vy_new = vx_new * s + vy * c
    else:
        # velX = velY*s + velX*c ; velY = velY*c - velX*s
        vx_new = vy * s + vx * c
        vy_new = vy * c - vx_new * s
    return vx_new, vy_new


def trace_rays(theta_deg: float, n: int = N_RAY):
    """在 R-y 平面追迹一组光线: 全部从楔中线(R轴,y=0)出发, 带不同 vy.

    返回 (rays, hits): rays 为 [(R,y),...] 折线; hits 为碰壁点列表.
    """
    slope = wedge_slope(theta_deg)
    rays, hits = [], []
    for k in range(n):
        vy0 = (k - (n - 1) / 2) / ((n - 1) / 2) * 0.55  # 归一化横向速度 [-0.55,0.55]
        vx0 = -1.0  # 朝 -R 方向(向轴心)传播
        R, y = R_DOMAIN, 0.0
        vx, vy = vx0, vy0
        pts = [(R, y)]
        local_hits = []
        for _ in range(60):
            if y > slope * R + 1e-9:
                upper = True
            elif y < -slope * R - 1e-9:
                upper = False
            else:
                upper = None
            if upper is not None:
                y = slope * R if upper else -slope * R
                pts.append((R, y))
                local_hits.append((R, y))
                vx, vy = reflect_velocity(vx, vy, theta_deg, upper)
            step = 32.0
            R += vx * step
            y += vy * step
            if R <= 0 or R > R_DOMAIN or abs(y) > 2.2 * R_DOMAIN:
                break
            pts.append((R, y))
        rays.append(pts)
        hits.extend(local_hits)
    return rays, hits


def draw_wedge_xy(ax, theta_deg: float, title: str, show_hits: bool = True):
    """R-y 平面俯视: 楔形边界 + 光线折线 + 碰壁点."""
    slope = wedge_slope(theta_deg)
    R = np.linspace(0, R_DOMAIN, 200)
    ax.fill_between(R, -slope * R, slope * R, color="#f59e0b", alpha=0.16,
                    label=f"楔形区域 (半角 {theta_deg / 2:.3g}°)")
    ax.plot(R, slope * R, color="#d97706", lw=1.6, label="上楔壁 y=+tan(θ/2)·R")
    ax.plot(R, -slope * R, color="#d97706", lw=1.6, label="下楔壁 y=-tan(θ/2)·R")
    ax.axhline(0, color="#1f77b4", lw=1.0, ls="--", label="楔中线 (ray 初始位置, y=0)")

    rays, hits = trace_rays(theta_deg)
    for pts in rays:
        arr = np.asarray(pts)
        ax.plot(arr[:, 0], arr[:, 1], color="#2563eb", lw=0.9, alpha=0.75)
    if show_hits and hits:
        h = np.asarray(hits)
        ax.scatter(h[:, 0], h[:, 1], s=12, color="#dc2626", zorder=6,
                   label=f"撞壁点 ({len(hits)} 处, 速度按 cosθ/sinθ 旋转)")

    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlim(0, R_DOMAIN)
    ylim = max(slope * R_DOMAIN, 40)
    ax.set_ylim(-ylim * 1.6, ylim * 1.6)
    ax.set_xlabel("R = x (μm)")
    ax.set_ylabel("切向 y (μm)")
    ax.set_title(title)
    ax.legend(loc="upper right", fontsize=8, framealpha=0.9)
    ax.grid(alpha=0.25)
    ax.set_aspect("auto")


def draw_wedge_3d(ax, theta_deg: float):
    """3D 楔形 + 靶 + 光线(在 z 方向有分量)."""
    slope = wedge_slope(theta_deg)
    R0, R1 = 0.0, R_DOMAIN
    z0, z1 = -Z_HALF, Z_HALF

    vertices = [
        [(R0, 0, z0), (R1, slope * R1, z0), (R1, slope * R1, z1), (R0, 0, z1)],
        [(R0, 0, z0), (R1, -slope * R1, z0), (R1, -slope * R1, z1), (R0, 0, z1)],
        [(R0, 0, z0), (R1, slope * R1, z0), (R1, -slope * R1, z0)],
        [(R0, 0, z1), (R1, slope * R1, z1), (R1, -slope * R1, z1)],
    ]
    ax.add_collection3d(Poly3DCollection(vertices, facecolor="#f59e0b",
                                         edgecolor="#d97706", linewidth=0.8, alpha=0.20))

    # 靶: z=0 处半径 650 um 的薄盘
    ang = np.linspace(0, 2 * np.pi, 60)
    rt = np.linspace(0, 650, 8)
    AG, RT = np.meshgrid(ang, rt)
    X = RT * np.cos(AG)
    Y = RT * np.sin(AG)
    Z = np.zeros_like(X)
    ax.plot_surface(X, Y, Z, color="#3b82f6", alpha=0.22, linewidth=0)

    rays, hits = trace_rays(theta_deg, n=12)
    for i, pts in enumerate(rays):
        arr = np.asarray(pts)
        vz = (i - 5.5) / 5.5 * 0.7
        zs = np.linspace(z1 * 0.85, z0 * 0.15, len(arr))
        ax.plot(arr[:, 0], arr[:, 1], zs, color="#2563eb", lw=1.1, alpha=0.8)
    h = np.asarray(hits) if hits else np.empty((0, 2))
    if len(h):
        ax.scatter(h[:, 0], h[:, 1], np.zeros(len(h)), s=10, color="#dc2626")

    ax.set_xlim(0, R_DOMAIN)
    ylim = max(slope * R_DOMAIN, 40)
    ax.set_ylim(-ylim, ylim)
    ax.set_zlim(z0, z1)
    ax.set_xlabel("R = x (μm)")
    ax.set_ylabel("切向 y (μm)")
    ax.set_zlabel("z (μm)")
    ax.set_title(f"3D-in-2D 楔形近似  θ={theta_deg:g}° (半角 {theta_deg / 2:g}°)")
    ax.view_init(elev=22, azim=-58)
    ax.grid(alpha=0.3)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theta", type=float, default=0.1, help="真实楔角(度), 默认 0.1")
    ap.add_argument("--exaggerated", type=float, default=20.0,
                    help="教学夸张角度(度), 默认 20 (真实 0.1° 在图上不可见)")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    # 图1: 2D 俯视对比 (真实 vs 夸张)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2))
    draw_wedge_xy(axes[0], a.theta,
                  f"真实楔角 θ={a.theta:g}° (斜率 tan(θ/2)={wedge_slope(a.theta):.3g})")
    draw_wedge_xy(axes[1], a.exaggerated,
                  f"教学夸张 θ={a.exaggerated:g}° (斜率 tan(θ/2)={wedge_slope(a.exaggerated):.3g})")
    fig.suptitle("楔形边界与光线追迹(俯视 R-y 平面) — 光线初始全部位于楔中线 y=0",
                 fontsize=13)
    fig.tight_layout()
    p1 = a.out / "wedge_xy_compare.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)

    # 图2: 3D 楔形(夸张角度)
    fig = plt.figure(figsize=(9, 7))
    ax = fig.add_subplot(111, projection="3d")
    draw_wedge_3d(ax, a.exaggerated)
    fig.suptitle("3D 楔块近似真实 3D 圆柱几何(角度夸张显示)", fontsize=13)
    p2 = a.out / "wedge_3d.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)

    # 图3: 速度旋转示意 (放大看一次撞壁)
    fig, ax = plt.subplots(figsize=(8, 6))
    th = a.exaggerated
    slope = wedge_slope(th)
    R = np.linspace(0, R_DOMAIN, 200)
    ax.fill_between(R, -slope * R, slope * R, color="#f59e0b", alpha=0.16)
    ax.plot(R, slope * R, color="#d97706", lw=1.8)
    ax.plot([250, 850], [slope * 250, slope * 850], color="#d97706", lw=1.0, ls=":")

    R_hit = 700.0
    y_hit = slope * R_hit
    ax.plot([850, R_hit], [0.25 * slope * 850, y_hit], color="#2563eb", lw=2.0,
            label="入射光线 (v)")
    vx, vy = -1.0, 0.45
    vx2, vy2 = reflect_velocity(vx, vy, th, True)
    scale = 170 / math.hypot(vx2, vy2)
    ax.annotate("", xy=(R_hit + vx2 * scale, y_hit + vy2 * scale),
                xytext=(R_hit, y_hit),
                arrowprops=dict(arrowstyle="-|>", color="#dc2626", lw=2.4))
    ax.plot(R_hit, y_hit, "o", color="#dc2626", ms=8)
    ax.annotate(f"撞上楔壁\nvelX=velX·cosθ-velY·sinθ\nvelY=velX·sinθ+velY·cosθ",
                xy=(R_hit, y_hit), xytext=(R_hit - 360, y_hit + slope * R_DOMAIN * 0.55),
                fontsize=9, arrowprops=dict(arrowstyle="->", color="#555", lw=1.0),
                bbox=dict(boxstyle="round,pad=0.4", fc="#fff7ed", ec="#f59e0b", alpha=0.95))
    ax.set_xlim(0, R_DOMAIN)
    ax.set_ylim(-slope * R_DOMAIN * 1.4, slope * R_DOMAIN * 2.6)
    ax.set_xlabel("R (μm)")
    ax.set_ylabel("y (μm)")
    ax.set_title(f"撞壁后的速度旋转(源码 ed_traceBlockRays2DCyl3D.F90:743-758), θ={th:g}°")
    ax.legend(loc="lower left", fontsize=9)
    ax.grid(alpha=0.25)
    p3 = a.out / "wedge_reflection.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)

    print(f"[wedge_3d] 真实 θ={a.theta:g}°, 夸张 θ={a.exaggerated:g}°")
    for p in (p1, p2, p3):
        print(f"[wedge_3d] {p}  ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
