"""柱坐标亮包逐帧诊断的集中配置（口径唯一定义源）。"""
from __future__ import annotations

SCENES = ("SandwichTxN_cylindrical2d", "SandwichTxN_cylindrical2d_one")
FIELDS = ("tele_eV", "nele", "zbar", "dens", "dens_targ", "dens_poly")
RAW_VARIABLES = ("dens", "ye", "sumy", "tele", "tion", "targ", "poly")

# 与 analysis_2d/diag_py/txn_diag/plotting.py::raw_vs_box_zoom 左图一致
BAND_X_UM = 125.0
HALF_X_UM = 25.0
HALF_AXIAL_UM = 12.0
BAND_HALF_UM = 5.0

VIDEO_DURATION_S = 32.0
PERCENTILES = (0.5, 99.5)
COLOR_SAMPLE_STRIDE = 8
SMOKE_FRAME_LIMIT = 3
MAX_SCATTER_POINTS = 30_000
# 连续绘图：IDW 插值网格 + 轻度高斯平滑
GRID_NX = 500
GRID_NY = 240
IDW_NEIGHBORS = 4
SMOOTH_SIGMA = 0.8
FIG_SIZE = (8.0, 4.2)
PNG_DPI = 150

# 亮包行为检测（现象量化口径；不推断物理来源）
BLOB_FIELDS = ("nele", "tele_eV", "dens_poly")
BLOB_BACKGROUND_SIGMA = 25.0  # 网格点数，约 2.5 µm
BLOB_THRESHOLD_DEX = 0.25     # 高于平滑背景 0.25 dex（约 78%）
BLOB_MIN_AREA_UM2 = 0.3       # 连通域最小面积
BLOB_MAX_AREA_UM2 = 80.0      # 超过此尺度视为背景整体变化而非局部亮包
BLOB_LINK_RADIUS_UM = 3.0     # 跨帧最近邻链接半径
BLOB_MAX_GAP_FRAMES = 2       # 允许缺失帧数
BLOB_MIN_LIFETIME_FRAMES = 2  # 至少连续/断续出现 2 帧才记为轨迹
