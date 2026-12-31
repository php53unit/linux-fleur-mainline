from pathlib import Path
import sys

want = [f"V250_BASE {i} {int(i < 10)} {int(i < 10)}" for i in range(12)]
want.append("V250_FACTS 1 7df -13")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V250_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V250_MISMATCH "+mode+" "+str(got[:4]))
print("V250_OK passes=2 rows=13 hardware=0")
