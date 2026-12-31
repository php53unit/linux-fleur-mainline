from pathlib import Path
import sys

rows = ["-116 0 0 0 -116", "-110 1 0 49 0", "-110 1 50 49 0",
        "-110 1 50 49 -116", "0 1 1 0 0", "0 0 0 0 0"]
want = [f"V249_SET {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V249_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V249_MISMATCH "+mode+" "+str(got[:4]))
print("V249_OK passes=2 rows=6 hardware=0")
