from pathlib import Path
import sys

rows = ["1 19 61"] * 3
want = [f"V247_OFF {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V247_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V247_MISMATCH "+mode+" "+str(got[:4]))
print("V247_OK passes=2 rows=3 hardware=0")
