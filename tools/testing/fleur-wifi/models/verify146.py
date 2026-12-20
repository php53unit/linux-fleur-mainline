from pathlib import Path
import sys

want = []
for i in range(256):
    reg = (0xffffffff, 0xdfffffff, 0xff00000c, 0xdf00000c)[i % 4]
    processed = int(not i & 8)
    requested = (i >> 2) & 1
    enabled = requested if i & 0xa0 == 0x80 else 0
    accepted = int(i & 0xf9 == 0x80)
    want.append(f"V146_IST {i} {reg:08x} {processed} {requested} {enabled} "
                f"{accepted} {10000 * accepted}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V146_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V146_MISMATCH "+mode+" "+str(got[:4]))
print("V146_OK passes=2 rows=256 hardware=0")
