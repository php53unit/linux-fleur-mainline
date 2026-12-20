from pathlib import Path
import sys

want = ["V190_REBIND 0 1 1 1", "V190_REBIND 1 1 1 1", "V190_REBIND 2 1 0 1"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V190_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V190_MISMATCH "+mode+" "+str(got[:4]))
print("V190_OK passes=2 rows=3 hardware=0")
