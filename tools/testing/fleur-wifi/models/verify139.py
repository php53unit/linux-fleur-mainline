from pathlib import Path
import sys

want = []
edges = [0, 0x8000, 0xa000, 0xa100, 0x20a100, 0x330100, 0x33f100, 0x597100]
for i, (start, end) in enumerate(zip(edges, edges[1:])):
    want.append(f"V139_MAP {i} {start:x} {end:x}")
for full in (0, 1):
    size = 16 * (3840 + 16) + full * 512 * (2352 + 16)
    maximum = (0x600000 - 1 - edges[-1]) // size
    for n in range(1, 9):
        end = edges[-1] + min(n, maximum) * size
        want.append(f"V139_GEN {full} {n} {int(n<=maximum)} {end:x}")
    for j in range(17):
        end = edges[-1] + (size if j > 8 else 0)
        want.append(f"V139_BOUND {full} {j} {int(j>8)} {end:x}")
want.append("V139_SPLIT 0 1 5a6200")
for flags in (1, 2, 3):
    want.append(f"V139_SPLIT {flags} 0 597100")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V139_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V139_MISMATCH "+mode+" "+str(got[:4]))
print("V139_OK passes=2 rows=61 hardware=0")
