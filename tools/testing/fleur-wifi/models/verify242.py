from pathlib import Path
import sys

want = [f"V242_ROUTE {i} {int(i in (0, 6))}" for i in range(7)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V242_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V242_MISMATCH "+mode+" "+str(got[:4]))
print("V242_OK passes=2 rows=7 hardware=0")
