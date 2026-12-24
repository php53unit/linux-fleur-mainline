from pathlib import Path
import sys

want = [f"V164_ADDR {i} {int(addr != 0)} {addr:x}"
        for i, addr in enumerate((0x1494104, 0x1d97ca8, 0x6e0264, 0, 0, 0))]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V164_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V164_MISMATCH "+mode+" "+str(got[:4]))
print("V164_OK passes=2 rows=6 hardware=0")
