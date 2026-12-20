from pathlib import Path
import sys

import errno

want = []
for mode in range(8):
    held = int(mode in (0, 2))
    first = -errno.EINVAL if mode & 1 else 0
    off = int(not first and not held)
    want.append(f"V181_WAKE {mode} 0 {first} 1 {off} {held}")
    second = -errno.EINVAL if not held and mode & 2 else 0
    off += int(not second and not held)
    want.append(f"V181_WAKE {mode} 1 {second} {2-held} {off} {held}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V181_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V181_MISMATCH "+mode+" "+str(got[:4]))
print("V181_OK passes=2 rows=16 hardware=0")
