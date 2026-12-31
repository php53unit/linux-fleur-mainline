from pathlib import Path
import sys

want = []
words = [0,0xffffffff,0x80000001,0xf0088000,0x12345679]
for k,base in enumerate([0,0xffffff81,0xa5a50001]):
    for i,index in enumerate([*range(41),63]):
        want.append(f"V122_ROW {k} {i} {base+2*index:08x} 0x{words[(i+k)%5]:08X}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V122_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V122_MISMATCH "+mode+" "+str(got[:4]))
print("V122_OK passes=2 rows=126 hardware=0")
