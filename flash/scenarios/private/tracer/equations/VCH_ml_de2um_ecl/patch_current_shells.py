from pathlib import Path

HERE = Path(__file__).resolve().parent / "flash_input"
OVERRIDES = [
    "Driver_evolveFlash.F90", "Driver_sourceTerms.F90", "RadTrans.F90",
    "Simulation_adjustEvolution.F90", "IO_outputInitial.F90",
    "IO_outputFinal.F90",
]
for name in ("run_flash.sh", "submit_flash.sh"):
    p = HERE / name
    s = p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    if "post-setup override" not in s:
        line = "    eval $SETUP_CMD\n"
        post = line + '    echo "  post-setup override: local F90 copies"\n'
        for f in OVERRIDES:
            post += f'    cp "$SCRIPT_DIR"/{f} "$SIM_SRC_DIR"/\n'
        if line not in s:
            raise RuntimeError(f"setup line not found in {name}")
        s = s.replace(line, post, 1)
    p.write_text(s, encoding="utf-8", newline="\n")
    print("patched", name)
