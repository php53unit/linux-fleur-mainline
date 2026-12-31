from pathlib import Path
import sys

want = ["V229_FW 4 0 1 1 1 1", "V229_FW 5 -34 1 0 0 1", "V229_FW 6 0 1 1 1 1"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V229_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V229_MISMATCH "+mode+" "+str(got[:4]))
print("V229_OK passes=2 rows=3 hardware=0")
