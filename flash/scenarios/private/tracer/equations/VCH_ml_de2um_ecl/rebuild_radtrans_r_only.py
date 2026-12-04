from pathlib import Path

T = Path(__file__).resolve().parent / "flash_input_templates"
orig = T / "RadTrans.F90.orig"
if not orig.exists():
    raise SystemExit("RadTrans.F90.orig missing")
s = orig.read_text(encoding="utf-8", errors="replace")

decl_old = "  real    :: f\n"
decl_new = "  real    :: f\n  integer :: ecl_rvar\n"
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
        select case(g)
"""
for i in range(1, 11):
    new += f"        case({i})\n          ecl_rvar = R{i:03d}_VAR\n"
new += """        case default
          ecl_rvar = 0
        end select

        do k = blkLimits(LOW,KAXIS), blkLimits(HIGH,KAXIS)
           do j = blkLimits(LOW,JAXIS), blkLimits(HIGH,JAXIS)
              do i = blkLimits(LOW,IAXIS), blkLimits(HIGH,IAXIS)
                 
                 ! Get the group radiation energy (erg/cm^3)
                 urad = blkPtr(gvar, i, j, k)
                 if (ecl_rvar > 0) blkPtr(ecl_rvar,i,j,k) = urad
"""
if old not in s:
    raise SystemExit("insertion point missing")
s = s.replace(old, new, 1)
(T / "RadTrans.F90").write_text(s, encoding="utf-8")
print("RadTrans rebuilt with r001-r010 only")
