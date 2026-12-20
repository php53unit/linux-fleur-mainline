from pathlib import Path
import sys

rows = (-61, -61, -61, -116, -112, -13, -13, 0, -116, -61)
want = [f"V244_OWNER {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V244_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V244_MISMATCH "+mode+" "+str(got[:4]))
print("V244_OK passes=2 rows=10 hardware=0")
