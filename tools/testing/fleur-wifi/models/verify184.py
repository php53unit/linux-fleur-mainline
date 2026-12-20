import errno
from pathlib import Path
import sys

want = [f"V184_SPI 285 317 4 {-errno.EINVAL}"]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V184_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V184_MISMATCH "+mode+" "+str(got[:4]))
print("V184_OK passes=2 rows=1 hardware=0")
