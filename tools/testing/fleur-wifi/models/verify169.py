from pathlib import Path
import sys

want = []
for i in range(64):
    first = (0, 1, 2, 257)[i // 4 % 4]
    second = (1, 2, 257, 0)[i // 4 % 4]
    count, value = ((0, i // 16 % 2), (1, first), (1, second), (2, second))[i % 4]
    gap = 2000 if value == 1 else 750
    want.append(f"V169_LOAD {i} {count} {value} {gap} {int(i >= 32 or value != 1)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V169_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V169_MISMATCH "+mode+" "+str(got[:4]))
print("V169_OK passes=2 rows=64 hardware=0")
