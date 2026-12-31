import errno
from pathlib import Path
import sys

want = [
    "V183_SKIP 0 0 1 1 1 0",
    f"V183_SKIP 1 {-errno.ENXIO} 0 0 0 0",
    "V183_SKIP 2 0 1 0 0 0",
    "V183_SKIP 3 0 1 0 0 0",
]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V183_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V183_MISMATCH "+mode+" "+str(got[:4]))
print("V183_OK passes=2 rows=4 hardware=0")
