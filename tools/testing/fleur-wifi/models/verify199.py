from pathlib import Path
import sys

want = ["V199_ORDER 0 0 1 1 0 1", "V199_ORDER 1 0 1 1 0 1",
        "V199_DEPTH 1 1 0", "V199_ORDER 1 1 1 1 0 1"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V199_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V199_MISMATCH "+mode+" "+str(got[:4]))
print("V199_OK passes=2 rows=4 hardware=0")
