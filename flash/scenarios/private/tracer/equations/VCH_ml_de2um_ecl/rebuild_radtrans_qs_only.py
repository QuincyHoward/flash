from pathlib import Path

T = Path(__file__).resolve().parent / "flash_input_templates"
orig = T / "RadTrans.F90.orig"
s = orig.read_text(encoding="utf-8", errors="replace")

decl_old = "  real    :: f\n"
decl_new = """  real    :: f
  integer :: ecl_qvar, ecl_svar
  real    :: del(MDIM), dxg, uradp1, condp, qgrp, sgrp
"""
s = s.replace(decl_old, decl_new, 1)

old = """        call Grid_getBlkIndexLimits(blklst(lb),blkLimits,blkLimitsGC)
        call Grid_getBlkPtr(blklst(lb), blkPtr)

        do k = blkLimits(LOW,KAXIS), blkLimits(HIGH,KAXIS)
           do j = blkLimits(LOW,JAXIS), blkLimits(HIGH,JAXIS)
              do i = blkLimits(LOW,IAXIS), blkLimits(HIGH,IAXIS)
                 
                 ! Get the group radiation energy (erg/cm^3)
                 urad = blkPtr(gvar, i, j, k)
"""
new = """        call Grid_getBlkIndexLimits(blklst(lb),blkLimits,blkLimitsGC)
        call Grid_getBlkPtr(blklst(lb), blkPtr)
        call Grid_getDeltas(blklst(lb), del)
        dxg = del(IAXIS)
        select case(g)
"""
for i in range(1, 11):
    new += (f"        case({i})\n"
            f"          ecl_qvar = Q{i:02d}_VAR\n"
            f"          ecl_svar = S{i:02d}_VAR\n")
new += """        case default
          ecl_qvar = 0
          ecl_svar = 0
        end select

        do k = blkLimits(LOW,KAXIS), blkLimits(HIGH,KAXIS)
           do j = blkLimits(LOW,JAXIS), blkLimits(HIGH,JAXIS)
              do i = blkLimits(LOW,IAXIS), blkLimits(HIGH,IAXIS)

                 ! Get the group radiation energy (erg/cm^3)
                 urad = blkPtr(gvar, i, j, k)
                 if (ecl_qvar > 0) then
                    uradp1 = blkPtr(gvar, min(i+1,blkLimitsGC(HIGH,IAXIS)), j, k)
                    condp = 0.5*(blkPtr(COND_VAR,i,j,k) &
                         + blkPtr(COND_VAR,min(i+1,blkLimitsGC(HIGH,IAXIS)),j,k))
                    qgrp = -condp*(uradp1 - urad)/dxg
                    blkPtr(ecl_qvar,i,j,k) = qgrp
                 end if
                 if (ecl_svar > 0) then
                    sgrp = (blkPtr(EMIS_VAR,i,j,k) &
                         - blkPtr(ABSR_VAR,i,j,k)*urad)*dt
                    blkPtr(ecl_svar,i,j,k) = sgrp
                 end if
"""
if old not in s:
    raise SystemExit("insertion point not found")
s = s.replace(old, new, 1)
(T / "RadTrans.F90").write_text(s, encoding="utf-8")
print("RadTrans rebuilt with q/s only; MGD r001-r010 are native outputs")
