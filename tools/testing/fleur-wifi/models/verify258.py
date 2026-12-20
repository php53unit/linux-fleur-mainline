from pathlib import Path
import sys

rows = (["0 0 0 2 0"] + ["0 -117 -117 2 1"] * 3 + ["0 -116 -117 2 1"] * 3
        + ["-110 -117 -117 1 1", "-110 -117 -117 2 1"]
        + ["-13 -117 -117 0 1"] * 2 + ["0 -16 0 2 0"])
want = [f"V258_OWNER {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V258_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V258_MISMATCH "+mode+" "+str(got[:4]))
print("V258_OK passes=2 rows=12 hardware=0")
