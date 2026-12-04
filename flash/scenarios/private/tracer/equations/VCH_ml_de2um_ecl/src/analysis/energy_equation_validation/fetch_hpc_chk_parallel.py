# -*- coding: utf-8 -*-
"""Parallel SFTP fetch of instrumented HPC chk for VCH_ml_de2um_ecl.

Strategy: one reused SFTP session per worker, byte-size validation,
.part atomic rename, and a final convergence pass for failures.
Only chk and optional run logs are downloaded; plotfiles are skipped.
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

HERE = Path(__file__).resolve()
SCENE = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[8]))
from flash._core.credentials._core import load_ssh_credentials  # noqa: E402
from flash.flash_run.remote.route_tester import (  # noqa: E402
    ROUTES_NC_E, RouteTester, test_and_select_best_route,
)

CONN_TIMEOUT = 60
SOCK_TIMEOUT = 1800
LOCAL_ROOT = SCENE / "flash_output"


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
    def __init__(self, cred: dict, remote_dir: str):
        self.cred = cred
        self.remote_dir = remote_dir
        self.local = threading.local()

    def get(self):
        conn = getattr(self.local, "conn", None)
        if conn is None:
            conn = _connect(self.cred)
            self.local.conn = conn
        return conn

    def drop(self) -> None:
        conn = getattr(self.local, "conn", None)
        if conn is not None:
            try:
                conn[1].close()
                conn[0].close()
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
    ap.add_argument("--remote-dir", required=True)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--include-log", action="store_true")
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
        print("remote has no chk")
        return 2

    print(f"fetch {len(names)} files "
          f"(chk={sum('_hdf5_chk_' in n for n in names)}), "
          f"workers={args.workers} -> {LOCAL_ROOT}", flush=True)
    pool = SFTPPool(cred, args.remote_dir)
    failed: list[str] = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(fetch_one, pool, n, attrs[n]): n for n in names}
        done = 0
        for fut in as_completed(futures):
            name = futures[fut]
            ok, err = fut.result()
            done += 1
            if ok:
                print(f"[{done}/{len(names)}] OK {name}", flush=True)
            else:
                failed.append(name)
                print(f"[{done}/{len(names)}] FAIL {name}: {err}", flush=True)

    for name in list(failed):
        ok, err = fetch_one(pool, name, attrs[name])
        if ok:
            failed.remove(name)
            print(f"[retry] OK {name}", flush=True)
        else:
            print(f"[retry] FAIL {name}: {err}", flush=True)

    n_chk = len(list(LOCAL_ROOT.glob("*hdf5_chk_*")))
    n_part = len(list(LOCAL_ROOT.glob("*.part")))
    print(f"[summary] chk={n_chk} failed={len(failed)} part={n_part}")
    return 0 if not failed and n_part == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
