from pathlib import Path
import sys

want = ["V214_HIF 0 2 1 0", "V214_HIF 1 2 2 0"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V214_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V214_MISMATCH "+mode+" "+str(got[:4]))
print("V214_OK passes=2 rows=2 hardware=0")
