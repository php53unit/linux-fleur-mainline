from pathlib import Path
import sys

want = []
for i in range(128):
    age = (0, 749, 750, 751, 1999, 2000, 2001, 2147485648)[i % 8]
    gap = 2000 if i & 8 else 750
    failed, logged, last, emit = (0 if i & 16 else 3), 2, 0xffffff00, 0
    if i < 32:
        emit = int(not failed or gap <= age < gap + 2**31)
        failed += 1
        logged += emit
        if emit:
            last = (last + age + 2100) % 2**32
    elif i < 64:
        failed = logged = 0
    want.append(f"V168_GAP {i} {emit} {failed} {logged} {last}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V168_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V168_MISMATCH "+mode+" "+str(got[:4]))
print("V168_OK passes=2 rows=128 hardware=0")
