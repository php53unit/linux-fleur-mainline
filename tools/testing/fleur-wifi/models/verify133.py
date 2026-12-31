from pathlib import Path
import sys

want = [
    "V133_MAP 81020000 c0000 180c0000",
    "V133_MAP 81021140 c1140 180c1140",
    "V133_MAP 8102fffc cfffc 180cfffc",
    "V133_MAP 81030000 a3000 0",
]
for flags in range(32):
    want.append(f"V133_STOP {flags} {int(flags == 8)}")
for low in (0, 2, 4, 6, 0xdead0001):
    for high in (6, 2, 0xffffffff, 0xdeadfeed):
        for flags in range(16):
            off = int(low != 6)
            ready = int(high in (6, 0xffffffff))
            edge = int((low, high, flags % 8) == (0, 6, 7))
            want.append(f"V133_EDGE {low:x} {high:x} {flags} {off} {ready} {int(low == 6 and flags < 8)} {edge}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V133_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V133_MISMATCH "+mode+" "+str(got[:4]))
print("V133_OK passes=2 rows=356 hardware=0")
