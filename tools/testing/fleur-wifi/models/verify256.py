from pathlib import Path
import sys

rows = ["-13 1 0", "-13 0 0", "0 0 1"] + ["-13 1 0"] * 4
want = [f"V256_EMI {i} {row}" for i, row in enumerate(rows)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V256_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V256_MISMATCH "+mode+" "+str(got[:4]))
print("V256_OK passes=2 rows=7 hardware=0")
