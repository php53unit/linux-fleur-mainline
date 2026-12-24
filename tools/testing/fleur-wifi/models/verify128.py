from pathlib import Path
import sys
want = []
for i in range(8):
    con = 0x6001 | ((i&3)<<1) | (0x30 if i&4 else 0)
    want.append(f"V128_CFG {i} 266 1662500 33250000 {con:x}")
for i in range(18):
    word = ((i%4)*256+(i//4)*1048576) if i<16 else (0xffffffff if i==16 else 0x90000002)
    ar,aw = int(bool(word & 0x100100)),int(bool(word & 0x200200))
    want.append(f"V128_STA {word:x} {ar} {aw} {ar|aw}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V128_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V128_MISMATCH "+mode+" "+str(got[:4]))
print("V128_OK passes=2 rows=26 hardware=0")
