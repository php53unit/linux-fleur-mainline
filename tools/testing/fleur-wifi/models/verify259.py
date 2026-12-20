from pathlib import Path
import sys

rows = (["-16 0 0 2 1 0"] * 2 + ["-16 -116 -117 1 0 1", "-16 -116 -117 2 0 1"] * 2
        + ["-16 0 -116 2 0 1"])
want = [f"V259_RACE {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V259_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V259_MISMATCH "+mode+" "+str(got[:4]))
print("V259_OK passes=2 rows=7 hardware=0")
