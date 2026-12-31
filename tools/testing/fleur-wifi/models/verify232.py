from pathlib import Path
import sys

rows = ("6635 -22 97 0 1", "6631 -22 0 0 1", "0 -22 0 -19 0", "ffff -22 0 -19 0")
want = ["V232_SELECT " + row for row in rows]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V232_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V232_MISMATCH "+mode+" "+str(got[:4]))
print("V232_OK passes=2 rows=4 hardware=0")
