from pathlib import Path
import sys

codes = (0, -34, -34, 0, -22, -22, -34, -34)
want = [f"V240_EMI {i} {j} {limit} {code}"
        for i, limit in enumerate((3855536, 3850464))
        for j, code in enumerate(codes)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V240_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V240_MISMATCH "+mode+" "+str(got[:4]))
print("V240_OK passes=2 rows=16 hardware=0")
