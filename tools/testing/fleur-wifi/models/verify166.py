from pathlib import Path
import sys

want = [f"V166_PCR {i} {trace}" for i, trace in enumerate((12, 3, 124, 34))]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V166_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V166_MISMATCH "+mode+" "+str(got[:4]))
print("V166_OK passes=2 rows=4 hardware=0")
