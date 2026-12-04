from pathlib import Path
import re, sys, collections
p = Path(sys.argv[1])
s = p.read_text(errors='replace')
names = re.findall(r'str="([^"]+)"', s)
print('count', len(names))
print('dups', [(k, v) for k, v in collections.Counter(names).items() if v > 1])
print('r001 lines', [l for l in s.splitlines() if 'r001' in l][:10])
