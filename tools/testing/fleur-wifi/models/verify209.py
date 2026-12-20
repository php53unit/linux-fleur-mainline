from pathlib import Path
import sys

want = ["V209_EXIT 0 1 1 1 1", "V209_EXIT 1 1 1 0 0", "V209_EXIT 2 0 1 0 0"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V209_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V209_MISMATCH "+mode+" "+str(got[:4]))
print("V209_OK passes=2 rows=3 hardware=0")
