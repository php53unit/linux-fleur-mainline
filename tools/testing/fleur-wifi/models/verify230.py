from pathlib import Path
import sys

rows = ("1 97 676136 0", "1 0 691064 0", "1 0 691064 0",
        "0 0 691064 0", "0 97 676136 0", "0 120 0 -22")
want = [f"V230_FLAVOR {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V230_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V230_MISMATCH "+mode+" "+str(got[:4]))
print("V230_OK passes=2 rows=6 hardware=0")
