from pathlib import Path
from itertools import product
import sys

want = []
for mode,pll,chip,idle in product(range(6),range(4),range(4),range(4)):
    fw = "8a00" if chip in (0,2) else "0"
    fields = (mode,pll,chip,idle,int(chip!=1),fw,int(idle<2),
              (0,10,9,0)[chip],(1,42,42,42)[idle],(0,40,41,41)[idle],
              int(mode in (3,5)),int(mode==3))
    want.append("V119_ROW "+" ".join(map(str,fields)))
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V119_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V119_MISMATCH "+mode+" "+str(got[:4]))
print("V119_OK passes=2 rows=384 hardware=0")
