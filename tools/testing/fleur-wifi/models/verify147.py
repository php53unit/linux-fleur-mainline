from pathlib import Path
import sys

want = []
for new in range(16):
    for old in range(16):
        full = 0 if old else new
        subset = new & (15 ^ old)
        want.append(f"V147_W1C {16*new+old} {0x1000002+4*full:x} {0x1000002+4*subset:x}")
for i in range(64):
    status = {13: 0, 29: 8, 45: 4, 61: 12}.get(i, 4)
    want.append(f"V147_GATE {i} {int(i in (13, 45))} {status:x}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V147_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V147_MISMATCH "+mode+" "+str(got[:4]))
print("V147_OK passes=2 rows=320 hardware=0")
