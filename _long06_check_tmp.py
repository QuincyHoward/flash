import sys
from flash.flash_run.remote.session import RemoteSession

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LOG = ("/publicfs01/fs1-e/home/scfa2696/PhySimX/PhySimX/simulation/flash/flash_sim/"
       "flash_logs/VTi_cartesian2d_one/long06/flash_VTi_cartesian2d_one_4989902.out")
with RemoteSession(verbose=False) as s:
    out, err, rc = s.run(f"sed -n '4055,4073p' {LOG}", timeout=90)
    print("RC", rc)
    print(out)
