from pathlib import Path
import sys

want = []
for mask in range(32):
    for phase in range(4):
        for drained in range(2):
            ok = phase == 3 and mask == 31
            visited = 0
            if phase:
                visited = next((i+1 for i in range(5) if not mask & (1 << i)), 5)
            early = drained if phase == 0 else 0
            released = 0 if ok else drained
            reset = int(phase != 0 and not ok)
            effects = "2 123 1 10000" if ok else "0 0 1 0"
            want.append(f"V144_SER {mask} {phase} {drained} {visited} "
                        f"{early} {released} {reset} {effects}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V144_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V144_MISMATCH "+mode+" "+str(got[:4]))
print("V144_OK passes=2 rows=256 hardware=0")
