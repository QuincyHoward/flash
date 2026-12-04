from pathlib import Path
import re, collections
p = Path('/root/QC/FLASH/FLASH4.8/QC/LaserSlab_VCHml_de2um_ecl/Simulation_mapIntToStr.F90')
s = p.read_text(encoding='utf-8', errors='replace')
pairs = re.findall(r'case\(\(MAPBLOCK_UNK\s*\*\s*MAPBLOCKSIZE\)\s*\+\s*(\d+)\);\s*str="([^"]+)"', s)
print('UNK name count', len(pairs))
names = [n for _, n in pairs]
print('dups', [(k, v) for k, v in collections.Counter(names).items() if v > 1])
print('first/last', pairs[:3], pairs[-3:])
