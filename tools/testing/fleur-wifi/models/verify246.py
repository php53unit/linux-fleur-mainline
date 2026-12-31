from pathlib import Path
import sys

rows = ["-16 1 0"] * 16
rows[8] = "0 3 2"
rows.extend(["-114 0 0", "-16 1 1", "-16 2 2", "-16 2 1", "-116 3 2"])
want = [f"V246_ENTRY {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V246_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V246_MISMATCH "+mode+" "+str(got[:4]))
print("V246_OK passes=2 rows=21 hardware=0")
