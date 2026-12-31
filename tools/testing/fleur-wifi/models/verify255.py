from pathlib import Path
import sys

rows = ["-19 1", "-116 1", "-2 12", "-95 123", "-13 1234", "0 1234"]
want = [f"V255_PATH {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V255_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V255_MISMATCH "+mode+" "+str(got[:4]))
print("V255_OK passes=2 rows=6 hardware=0")
