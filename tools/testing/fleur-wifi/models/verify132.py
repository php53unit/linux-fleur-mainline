from pathlib import Path
import sys

want = []
for word in (0, 2, 4, 6, 7, 0xffffffff, 0xdeadfeed, 0xdead0001):
    for flags in range(32):
        match = int(word in (6, 7, 0xffffffff))
        driver = int(flags % 8 == 3)
        sample = int(flags == 27 and word in (6, 7))
        want.append(f"V132_ROW {word:x} {flags} 1 {match} {driver} {sample}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V132_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V132_MISMATCH "+mode+" "+str(got[:4]))
print("V132_OK passes=2 rows=256 hardware=0")
