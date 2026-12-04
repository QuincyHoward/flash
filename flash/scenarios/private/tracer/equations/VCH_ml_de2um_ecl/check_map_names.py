from pathlib import Path
import re, sys
p = Path(sys.argv[1])
s = p.read_text(encoding='utf-8', errors='replace')
print('mg01 lines', [l for l in s.splitlines() if 'mg01' in l][:3])
print('nonrep lines', [l for l in s.splitlines() if 'nonrep' in l][:3])
