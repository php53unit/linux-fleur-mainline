from pathlib import Path
import sys

rows = ["0 0 1 1 0 2", "0 -116 0 1 0 2", "0 -117 0 1 0 2"]
want = [f"V260_BIND {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V260_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V260_MISMATCH "+mode+" "+str(got[:4]))
print("V260_OK passes=2 rows=3 hardware=0")
