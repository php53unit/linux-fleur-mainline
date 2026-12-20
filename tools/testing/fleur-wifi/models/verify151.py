from pathlib import Path
import sys

want = []
for base in range(0, 512, 64):
    want.extend([f"V151_EMI {base+0x24:x}", f"V151_TOP {base+0x29:x}"])
for i in range(64):
    want.append(f"V151_AW {i} {int(i & 28 == 28)} {int(i == 55)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V151_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V151_MISMATCH "+mode+" "+str(got[:4]))
print("V151_OK passes=2 rows=80 hardware=0")
