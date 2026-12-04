# -*- coding: utf-8 -*-
"""并行分包下载 HPC chk（flash-hpc-fetch 策略）。

要点：线程内复用 SFTP 会话、线程间隔离；逐文件字节数校验；.part 临时文件 +
原子改名；失败集顺序收敛遍。只取 chk（与日志），不下载 plt。
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import paramiko

sys.path.insert(0, str(Path(__file__).resolve().parents[7]))  # 仓库根（flash 包所在）
from flash._core.credentials._core import load_ssh_credentials  # noqa: E402
from flash.flash_run.remote.route_tester import (  # noqa: E402
    ROUTES_NC_E, RouteTester, test_and_select_best_route,
)

CONN_TIMEOUT = 60
SOCK_TIMEOUT = 1800
LOCAL_ROOT = (Path(__file__).resolve().parents[2] / "flash_output"
              / "outputfiles" / "run_hpc_1p6ns")


def _connect(cred: dict) -> tuple[paramiko.SSHClient, paramiko.SFTPClient]:
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(cred["host"], port=int(cred["port"]),
                username=cred["username"], password=cred["password"],
                timeout=CONN_TIMEOUT, banner_timeout=60, auth_timeout=60)
    cli.get_transport().set_keepalive(20)
    sftp = cli.open_sftp()
    sftp.get_channel().settimeout(SOCK_TIMEOUT)
    return cli, sftp


class SFTPPool:
    """threading.local：每 worker 一个复用会话，失败即丢弃重建。"""
    def __init__(self, cred: dict, remote_dir: str):
        self.cred = cred
        self.remote_dir = remote_dir
        self.local = threading.local()

    def get(self):
        c = getattr(self.local, "conn", None)
        if c is None:
            c = _connect(self.cred)
            self.local.conn = c
        return c

    def drop(self) -> None:
        c = getattr(self.local, "conn", None)
        if c is not None:
            try:
                c[1].close()
                c[0].close()
            except Exception:
                pass
            self.local.conn = None


def fetch_one(pool: SFTPPool, name: str, expect: int) -> tuple[bool, str]:
    LOCAL_ROOT.mkdir(parents=True, exist_ok=True)
    tmp = LOCAL_ROOT / (name + ".part")
    dst = LOCAL_ROOT / name
    err = ""
    for attempt in range(3):
        try:
            _cli, sftp = pool.get()
            sftp.get(f"{pool.remote_dir}/{name}", str(tmp))
            got = tmp.stat().st_size
            if got != expect:
                if tmp.exists():
                    os.remove(tmp)
                raise IOError(f"size {got} != {expect}")
            if dst.exists():
                os.remove(dst)
            shutil.move(str(tmp), str(dst))
            return True, ""
        except Exception as exc:  # noqa: BLE001
            err = f"{type(exc).__name__}: {exc}"
            pool.drop()
            time.sleep(1 + attempt)
    return False, err


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--remote-dir", required=True,
                    help="远端 outputfiles_* 绝对路径（SFTP 不展开 ~）")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--include-log", action="store_true",
                    help="同时下载 .log/.txt 运行日志（chk 始终下载）")
    args = ap.parse_args()

    cred = load_ssh_credentials("flash_ssh")
    best = test_and_select_best_route(
        RouteTester.account_label("flash_ssh", cred), ROUTES_NC_E)
    if best:
        cred = dict(cred)
        cred["host"] = best["host"]
        cred["port"] = best["port"]
        cred["username"] = best["username"]
        print(f"[route] {best['host']}:{best['port']} ({best['latency_ms']:.0f}ms)")
    cli, sftp = _connect(cred)
    try:
        attrs = {a.filename: a.st_size
                 for a in sftp.listdir_attr(args.remote_dir)}
    finally:
        sftp.close()
        cli.close()

    names = sorted(n for n in attrs if "_hdf5_chk_" in n)
    if args.include_log:
        names += sorted(n for n in attrs
                        if n.endswith((".log", ".txt")) and "_hdf5_" not in n)
    if not names:
        print("远端无可下载 chk")
        return 2
    print(f"待下载 {len(names)} 个文件（chk={sum('_hdf5_chk_' in n for n in names)}），"
          f"workers={args.workers} → {LOCAL_ROOT}", flush=True)

    pool = SFTPPool(cred, args.remote_dir)
    failed: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(fetch_one, pool, n, attrs[n]): n for n in names}
        done = 0
        for fut in as_completed(futures):
            name = futures[fut]
            ok, err = fut.result()
            done += 1
            if not ok:
                failed.append(name)
            if done % 20 == 0 or not ok:
                print(f"  [{done}/{len(names)}] {'FAIL' if not ok else 'OK'} "
                      f"{name} {err}", flush=True)

    for rnd in range(3):
        if not failed:
            break
        pending, failed = failed, []
        print(f"收敛遍 {rnd + 1}: {len(pending)} 个", flush=True)
        for name in pending:
            ok, err = fetch_one(pool, name, attrs[name])
            if not ok:
                failed.append(name)
            print(f"  {'OK' if ok else 'FAIL'} {name} {err}", flush=True)

    print(f"完成: {len(names) - len(failed)}/{len(names)}；失败={failed}")
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
