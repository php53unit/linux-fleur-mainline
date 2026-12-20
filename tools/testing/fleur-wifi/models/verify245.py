from pathlib import Path
import sys

rows = ("-22 -22 0 0 0 0", "-16 -114 1 0 0 0", "-16 -114 1 1 0 0",
        "-16 -114 2 1 0 0", "-16 -114 2 1 1 0", "-16 -114 2 1 1 1", "0 -114 2 1 1 1")
want = [f"V245_PORT {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V245_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V245_MISMATCH "+mode+" "+str(got[:4]))
print("V245_OK passes=2 rows=7 hardware=0")
