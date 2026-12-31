from pathlib import Path
import sys

want = ["V215_GATE 0 1 1 0 0 0", "V215_GATE 1 2 2 0 0 0", "V215_GATE 2 2 2 0 0 0"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V215_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V215_MISMATCH "+mode+" "+str(got[:4]))
print("V215_OK passes=2 rows=3 hardware=0")
