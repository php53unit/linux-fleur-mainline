from pathlib import Path
import sys

pairs = [
    ("1 0 0", "2 6635 97"), ("1 0 0", "2 6631 0"),
    ("1 6635 97", "1 6635 97"), ("1 6631 0", "1 6631 0"),
    ("1 ffff 0", "1 ffff 0"), ("1 0 0", "2 0 0"),
]
want = [f"V233_ADIE {i} {j} {row}" for i, pair in enumerate(pairs)
        for j, row in enumerate(pair)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V233_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V233_MISMATCH "+mode+" "+str(got[:4]))
print("V233_OK passes=2 rows=12 hardware=0")
