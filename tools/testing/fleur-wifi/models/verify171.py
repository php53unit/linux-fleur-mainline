from pathlib import Path
import sys

want = []
for i in range(64):
    irq, mask = i % 4, i // 4 % 4
    event = bool(i & 10)
    if event:
        mask ^= int(bool(i & 16))
        irq ^= int(bool(i & 32))
    data = bool((i | mask) & 1)
    trace = ((0, 2), (1, 12))[event][data]
    want.append(f"V171_RX {i} {trace} {irq} {mask}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V171_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V171_MISMATCH "+mode+" "+str(got[:4]))
print("V171_OK passes=2 rows=64 hardware=0")
