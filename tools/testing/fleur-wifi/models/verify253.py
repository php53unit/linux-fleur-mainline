from pathlib import Path
import sys

rows = ["-110 1 1 0 1 0 0", "-110 1 1 -117 1 1 1", "-110 -5 0 -61 0 1 0"]
want = [f"V253_GET {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V253_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V253_MISMATCH "+mode+" "+str(got[:4]))
print("V253_OK passes=2 rows=3 hardware=0")
