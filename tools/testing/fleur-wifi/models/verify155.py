from pathlib import Path
import sys

want = []
for i in range(256):
    old = sum(bit for j, bit in enumerate((256, 512, 1048576, 2097152)) if i & (1 << j))
    live = (2097152, 102) if i & 64 else (0, 85 if i & 48 == 48 else 0)
    status, data = live if i >= 128 else (old, 85)
    want.append(f"V155_RST {i} {status:x} {data:x} {int(bool(status))} {live[0]:x} {live[1]:x} {(0,1,3,7)[i//16%4]}")
aw = (0, 512, 2097152, 2097664)
for i in range(16):
    want.append(f"V155_IRQ {i} {aw[i%4]:x} {aw[i%4 | i//4]:x} {int(i != 0)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V155_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V155_MISMATCH "+mode+" "+str(got[:4]))
print("V155_OK passes=2 rows=272 hardware=0")
