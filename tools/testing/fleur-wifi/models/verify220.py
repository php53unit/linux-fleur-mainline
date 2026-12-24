from pathlib import Path
import sys

want = []
for flags in range(8):
    rows = ["0 0"] * 3 + ["1 300" if flags else "1 2000"]
    want.extend(f"V220_TIMER {4 * flags + j} {row}" for j, row in enumerate(rows))
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V220_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V220_MISMATCH "+mode+" "+str(got[:4]))
print("V220_OK passes=2 rows=32 hardware=0")
