from pathlib import Path
import sys

rows = ["0 1 0", "1 1 1", "1 1 1", "1 1 1", "1 1 0"]
want = [f"V222_OID {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V222_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V222_MISMATCH "+mode+" "+str(got[:4]))
print("V222_OK passes=2 rows=5 hardware=0")
