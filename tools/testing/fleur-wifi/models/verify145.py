from pathlib import Path
import sys

want = []
for phase in range(3):
    for mask in range(64):
        first = int(phase == 0)
        timer = 10000 if first and mask not in (31, 63) else 0
        busy = int(mask % 16 != 15)
        want.append(f"V145_IRQ {phase*64+mask} {first} 0 {timer} {busy} {int(mask == 63)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V145_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V145_MISMATCH "+mode+" "+str(got[:4]))
print("V145_OK passes=2 rows=192 hardware=0")
