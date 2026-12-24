from pathlib import Path
import sys

rows = ["0 1 691064 1 1 1 1"] + ["-110 0 0 0 0 0 1"] * 2
rows += ["-19 0 0 0 0 0 1"] * 2 + ["0 1 676136 1 1 1 1"]
want = [f"V236_GATE {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V236_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V236_MISMATCH "+mode+" "+str(got[:4]))
print("V236_OK passes=2 rows=6 hardware=0")
