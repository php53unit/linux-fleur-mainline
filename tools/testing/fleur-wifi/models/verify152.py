from pathlib import Path
import sys

want = []
for base in range(0, 512, 64):
    want.append(f"V152_ID {base+0x29:x} 1 0")
for i in range(256):
    accepted = int(i % 4 == 3)
    matched = int(i % 8 == 7)
    left = (i >> 4 & 1) + (1 - matched)
    allow = int(i in (39, 47))
    want.append(f"V152_B {i} {i >> 3 & 1} {accepted} {matched} {left} {allow}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V152_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V152_MISMATCH "+mode+" "+str(got[:4]))
print("V152_OK passes=2 rows=264 hardware=0")
