# -*- coding: utf-8 -*-
"""审计独立插桩场景的 chk 是否包含全部直接导出变量。"""
from __future__ import annotations

import csv
from pathlib import Path

import h5py

from closure_config import DATA, EXPECTED_VARS, ROOT

OUT = DATA / 'variable_audit.csv'


def main() -> int:
    chk_dir = ROOT / 'flash_output'
    files = sorted(chk_dir.glob('*hdf5_chk_*'))
    if not files:
        files = sorted((chk_dir / 'outputfiles').glob('*/*hdf5_chk_*'))
    DATA.mkdir(parents=True, exist_ok=True)
    if not files:
        rows = [{'variable': v, 'present': 'no'} for v in EXPECTED_VARS]
        (DATA / 'audit_status.txt').write_text('INTERIM: no valid chk produced\n', encoding='utf-8')
    else:
        with h5py.File(files[-1], 'r') as f:
            names = [str(n) for n in f['unknown names'][()]]
        rows = [{'variable': v,
                 'present': 'yes' if any(v in n for n in names) else 'no'}
                for v in EXPECTED_VARS]
        (DATA / 'audit_status.txt').write_text(
            f'chk: {files[-1]}\npresent: '
            f"{sum(r['present']=='yes' for r in rows)}/{len(rows)}\n",
            encoding='utf-8')
    with OUT.open('w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=['variable', 'present'])
        w.writeheader()
        w.writerows(rows)
    print((DATA / 'audit_status.txt').read_text(encoding='utf-8'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
