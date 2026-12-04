from pathlib import Path
import re, collections
for sim in ['LaserSlab_VCHml_de2um_efx', 'LaserSlab_VCHml_de2um_ecl']:
    p = Path(f'/root/QC/FLASH/FLASH4.8/QC/{sim}/Simulation_mapIntToStr.F90')
    if not p.exists():
        continue
    s = p.read_text(encoding='utf-8', errors='replace')
    pairs = re.findall(r'case\(\(MAPBLOCK_UNK\s*\*\s*MAPBLOCKSIZE\)\s*\+\s*(\d+)\);\s*str="([^"]+)"', s)
    names = [n for _, n in pairs]
    long = [(n, len(n)) for n in names if len(n) > 4]
    print(sim, 'count', len(names), 'long', long[:20], 'dup4', [(k,v) for k,v in collections.Counter(n[:4] for n in names).items() if v>1])
