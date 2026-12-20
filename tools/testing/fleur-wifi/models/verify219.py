from pathlib import Path
import sys

want = [f"V219_POWER {i} 4 {i % 4} {int(i in (3, 7, 11, 15))} {int(i == 0)}"
        for i in range(16)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V219_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V219_MISMATCH "+mode+" "+str(got[:4]))
print("V219_OK passes=2 rows=16 hardware=0")
