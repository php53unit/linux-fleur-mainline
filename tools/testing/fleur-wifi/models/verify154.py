from pathlib import Path
import sys

want = []
for i in range(32):
    want.append(f"V154_AW {i} {512+8*i:x} {516+8*i:x} {640+4*i:x} {int(i<8)}")
for i in range(64):
    irq = int(i % 16 in (9, 10, 11, 13, 14, 15))
    held = i % 32 in (5, 6, 7, 13, 14, 15, 22, 23, 30, 31)
    data = "2d8" if held or i >= 32 else "102d8"
    want.append(f"V154_HALT {i} {irq} {int(held)} 29c {data} {'40' if held else '80'}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V154_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V154_MISMATCH "+mode+" "+str(got[:4]))
print("V154_OK passes=2 rows=96 hardware=0")
