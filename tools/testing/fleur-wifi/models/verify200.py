from pathlib import Path
import sys

want = ["V200_HELD 0 0 1 1 1", "V200_OPEN 0 0 0 0",
        "V200_HELD 1 1 0 1 1", "V200_OPEN 1 0 0 0"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V200_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V200_MISMATCH "+mode+" "+str(got[:4]))
print("V200_OK passes=2 rows=4 hardware=0")
