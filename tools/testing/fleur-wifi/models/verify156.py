from pathlib import Path
import sys

want = []
for i in range(256):
    reset = 3 if i & 0x28 == 8 else 0
    writes = 3 if i in (14, 78, 142, 206) else 0
    saved = "240" if i % 2 else "200"
    want.append(f"V156_ARM {i} {reset} {writes} {int(i == 14)} {saved} 55")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V156_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V156_MISMATCH "+mode+" "+str(got[:4]))
print("V156_OK passes=2 rows=256 hardware=0")
