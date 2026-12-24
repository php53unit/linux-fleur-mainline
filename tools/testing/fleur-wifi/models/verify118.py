from pathlib import Path
from itertools import product
import sys

want = ["V118_AFE 0 0 0 0 0 0","V118_AFE 1 2 1 1 40088 0",
        "V118_AFE 2 2 0 1 40088 a8808800"]
for req,ready,xo,a in product(range(4),range(4),range(2),range(2)):
    missing=sum(bit for bit in (1,2) if req&bit and not ready&bit)
    mismatch=int(a != ready//2)
    false_positive=int(a==1 and xo*(ready%2)==0)
    want.append(f"V118_ROW {req} {ready} {xo} {a} {missing} {mismatch} {false_positive}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V118_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V118_MISMATCH "+mode+" "+str(got[:4]))
print("V118_OK passes=2 rows=67 hardware=0")
