from pathlib import Path
import sys

rows = ("-22 0 97 0", "-61 0 97 0", "0 1 0 0", "0 1 97 97",
        "-84 0 97 0", "-84 1 0 0", "-22 1 120 120", "0 1 97 97")
want = [f"V231_DT {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V231_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V231_MISMATCH "+mode+" "+str(got[:4]))
print("V231_OK passes=2 rows=8 hardware=0")
