from pathlib import Path
import sys

want = []
for i in range(256):
    mapped = (i >> 1) & 1
    hif = int(not i & 4)
    idle = 1 - i % 2
    candidate = int(i & 0x8d == 0x8c)
    allow = int(i & 0xf9 == 0xc8)
    want.append(f"V150_AXI {i} {mapped} {hif} {idle} {candidate} {allow}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V150_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V150_MISMATCH "+mode+" "+str(got[:4]))
print("V150_OK passes=2 rows=256 hardware=0")
