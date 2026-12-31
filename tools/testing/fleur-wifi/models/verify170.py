from pathlib import Path
import sys

want = []
for i in range(256):
    wake = i & 35 == 32
    mask = 0x80000001 if i & 16 else 0
    if wake:
        mask |= (i >> 2) & 3
    want.append(f"V170_WAKE {i} {0 if wake else 15} {21 if wake else 0} "
                f"{mask:x} {19 if wake else 0:x} {int(i >= 224)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V170_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V170_MISMATCH "+mode+" "+str(got[:4]))
print("V170_OK passes=2 rows=256 hardware=0")
