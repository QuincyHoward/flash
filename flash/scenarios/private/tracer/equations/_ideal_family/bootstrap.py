from __future__ import annotations

import re
from pathlib import Path

ECL_TEMPLATES = Path(__file__).resolve().parents[1] / "VCH_ml_de2um_ecl" / "flash_input_templates"
FAMILY_TEMPLATES = Path(__file__).resolve().parent / "templates"

RADTRANS_EXTRA_LINES = """
  integer :: ecl_evar, ecl_avar, ecl_dvar, ecl_lvar
"""


def _replace_sim_comment(text: str) -> str:
    return re.sub(r"SimulationMain/VCH_ml_de2um_ecl", "SimulationMain/@@SIM_NAME@@", text)


def bootstrap_templates() -> None:
    FAMILY_TEMPLATES.mkdir(parents=True, exist_ok=True)
    names = [
        "Driver_evolveFlash.F90",
        "Driver_sourceTerms.F90",
        "RadTrans.F90",
        "Simulation_adjustEvolution.F90",
        "IO_outputInitial.F90",
        "IO_outputFinal.F90",
        "patch_flash_maps.py",
        "io_h5create_dataset.c",
    ]
    for name in names:
        text = (ECL_TEMPLATES / name).read_text(encoding="utf-8", errors="replace")
        text = _replace_sim_comment(text)
        if name == "RadTrans.F90":
            text = text.replace(
                "  integer :: ecl_qvar, ecl_svar\n",
                "  integer :: ecl_qvar, ecl_svar\n" + RADTRANS_EXTRA_LINES,
                1,
            )
            text = text.replace(
                "          ecl_qvar = Q01_VAR\n          ecl_svar = S01_VAR\n",
                "          ecl_qvar = Q01_VAR\n          ecl_svar = S01_VAR\n"
                "          ecl_evar = E01_VAR\n          ecl_avar = A01_VAR\n"
                "          ecl_dvar = D01_VAR\n          ecl_lvar = L01_VAR\n",
                1,
            )
            for g in range(2, 11):
                text = text.replace(
                    f"          ecl_qvar = Q{g:02d}_VAR\n          ecl_svar = S{g:02d}_VAR\n",
                    f"          ecl_qvar = Q{g:02d}_VAR\n          ecl_svar = S{g:02d}_VAR\n"
                    f"          ecl_evar = E{g:02d}_VAR\n          ecl_avar = A{g:02d}_VAR\n"
                    f"          ecl_dvar = D{g:02d}_VAR\n          ecl_lvar = L{g:02d}_VAR\n",
                    1,
                )
            text = text.replace(
                "          ecl_qvar = 0\n          ecl_svar = 0\n",
                "          ecl_qvar = 0\n          ecl_svar = 0\n"
                "          ecl_evar = 0\n          ecl_avar = 0\n"
                "          ecl_dvar = 0\n          ecl_lvar = 0\n",
                1,
            )
            text = text.replace(
                "                 if (ecl_svar > 0) then\n"
                "                    sgrp = (blkPtr(EMIS_VAR,i,j,k) &\n"
                "                         - blkPtr(ABSR_VAR,i,j,k)*urad)*dt\n"
                "                    blkPtr(ecl_svar,i,j,k) = sgrp\n"
                "                 end if\n",
                "                 if (ecl_svar > 0) then\n"
                "                    sgrp = (blkPtr(EMIS_VAR,i,j,k) &\n"
                "                         - blkPtr(ABSR_VAR,i,j,k)*urad)*dt\n"
                "                    blkPtr(ecl_svar,i,j,k) = sgrp\n"
                "                 end if\n"
                "                 if (ecl_evar > 0) blkPtr(ecl_evar,i,j,k) = blkPtr(EMIS_VAR,i,j,k)\n"
                "                 if (ecl_avar > 0) blkPtr(ecl_avar,i,j,k) = blkPtr(ABSR_VAR,i,j,k)\n"
                "                 if (ecl_dvar > 0) blkPtr(ecl_dvar,i,j,k) = blkPtr(COND_VAR,i,j,k)\n"
                "                 if (ecl_lvar > 0) blkPtr(ecl_lvar,i,j,k) = blkPtr(FLLM_VAR,i,j,k)\n",
                1,
            )
        (FAMILY_TEMPLATES / f"{name}.in").write_text(
            text.replace("\r\n", "\n"), encoding="utf-8", newline="\n"
        )


if __name__ == "__main__":
    bootstrap_templates()
