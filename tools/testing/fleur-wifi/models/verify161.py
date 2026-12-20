from pathlib import Path
import sys

want = []
for index in range(15):
    for value in (0, 65535, 65536, 2147483689 + 64*index):
        want.append(f"V161_RAW {index} {value:04x} {value:08x}")
for i in range(256):
    pair = int(i & 0x6d == 0x6d)
    candidates = int(i & 0x7d == 0x7d)
    want.append(f"V161_PAIR {i} {int(i%4 != 0)} {pair} {candidates} {i//128}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V161_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V161_MISMATCH "+mode+" "+str(got[:4]))
print("V161_OK passes=2 rows=316 hardware=0")
