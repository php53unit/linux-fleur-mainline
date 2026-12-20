from pathlib import Path
import sys

want = []
for i in range(256):
    irq = int(i & 11 == 9)
    pending = i & 14 in (8, 12, 14)
    opened = i & 0xb0 == 0x30 and not pending
    restart = int(opened and i & 64 != 0)
    status = 4 if pending or restart else 0
    want.append(f"V148_MCU {i} {irq} {int(opened)} {status} {restart} {10000*restart}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V148_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V148_MISMATCH "+mode+" "+str(got[:4]))
print("V148_OK passes=2 rows=256 hardware=0")
