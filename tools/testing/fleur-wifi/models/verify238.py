from pathlib import Path
import sys

sizes = (676136, 691064, 691064)
want = [f"V238_GATE {i} -74 1 {size} 1 0 0 1" for i, size in enumerate(sizes, 6)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V238_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V238_MISMATCH "+mode+" "+str(got[:4]))
print("V238_OK passes=2 rows=3 hardware=0")
