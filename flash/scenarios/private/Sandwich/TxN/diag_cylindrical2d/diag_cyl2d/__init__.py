"""cylindrical2d 亮包逐帧诊断包。"""
import os

# 进程池下限制 BLAS/OMP 线程，避免多 worker 各自开满线程导致内存分配失败
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_name, "1")
