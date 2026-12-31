from pathlib import Path
import sys

want = []
for opcode, delta in ((0x97bf3740, -0x1032300), (0x17bf3740, -0x1032300),
                      (0x94000001, 4), (0x14000000, 0), (0x15ffffff, 134217724),
                      (0x96000000, -134217728), (0xd63f0120, None), (0x54000000, None)):
    target = (0x1711e6c + delta) % (1 << 32) if delta is not None else 0
    want.append(f"V163_BRANCH {opcode:08x} {int(delta is not None)} {target:08x}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V163_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V163_MISMATCH "+mode+" "+str(got[:4]))
print("V163_OK passes=2 rows=8 hardware=0")
