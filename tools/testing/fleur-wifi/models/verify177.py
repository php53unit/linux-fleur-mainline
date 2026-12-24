from pathlib import Path
import sys

want = []
for i in range(128):
    off = i % 4 != 1
    eligible = i & 28 == 4
    checked = eligible and not off
    allowed = eligible and not (checked and i & 32)
    later = i // 64 if i & 2 else -1
    want.append(f"V177_OFF {i} {int(off)} {int(checked)} {int(allowed)} {later}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V177_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V177_MISMATCH "+mode+" "+str(got[:4]))
print("V177_OK passes=2 rows=128 hardware=0")
