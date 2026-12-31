from pathlib import Path
import sys

want = []
for i in range(32):
    ready = i % 8 == 7
    probe = 0 if ready else (-12 if i % 2 else -19)
    dump = int(i >= 8) if ready else -1
    want.append(f"V162_PROBE {i} {probe} {dump}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V162_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V162_MISMATCH "+mode+" "+str(got[:4]))
print("V162_OK passes=2 rows=32 hardware=0")
