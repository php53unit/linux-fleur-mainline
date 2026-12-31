from pathlib import Path
import sys

want = []
for i in range(16):
    ack = sum(b for j, b in enumerate((0x2000, 0x4000, 0x10000, 0x40000)) if i & (1 << j))
    old = sum(1 << j for j, b in enumerate((0x40000, 0x4000, 0x2000, 0x10000)) if ack & b)
    want.append(f"V248_ACK {ack:x} {old:x} {int(i == 15)} {int(i == 0)} 1")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V248_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V248_MISMATCH "+mode+" "+str(got[:4]))
print("V248_OK passes=2 rows=16 hardware=0")
