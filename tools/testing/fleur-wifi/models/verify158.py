from pathlib import Path
import sys

want = []
for i in range(256):
    config = int(i & 0xcb == 0xc2)
    event = int(i in (230, 246))
    if i % 2:
        first = 0 if i & 32 else 512
        last = first + (2097152 if i & 4 else 0)
    else:
        first = 0x6007 if i & 2 else 0
        last = first ^ (i >> 3 & 1)
    want.append(f"V158_AO {i} {i//16%2} {config} {event} {first:x} {last:x}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V158_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V158_MISMATCH "+mode+" "+str(got[:4]))
print("V158_OK passes=2 rows=256 hardware=0")
