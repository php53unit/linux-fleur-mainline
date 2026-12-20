from pathlib import Path
import sys

want = [f"V228_LAYOUT {i} {rc}" for i, rc in enumerate((0, 0, -90, -90, -22, -34, -34, -74))]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V228_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V228_MISMATCH "+mode+" "+str(got[:4]))
print("V228_OK passes=2 rows=8 hardware=0")
