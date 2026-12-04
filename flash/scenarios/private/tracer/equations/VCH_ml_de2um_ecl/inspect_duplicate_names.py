from pathlib import Path
import re, collections
p = Path('/root/QC/FLASH/FLASH4.8/QC/LaserSlab_VCHml_de2um_ecl/Simulation_mapIntToStr.F90')
s = p.read_text(encoding='utf-8', errors='replace')
names = re.findall(r'str="([^"]+)"', s)
dup = [(k, v) for k, v in collections.Counter(names).items() if v > 1]
print('count', len(names))
print('dups', dup)
