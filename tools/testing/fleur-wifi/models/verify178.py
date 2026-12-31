from pathlib import Path
import sys

want = []
for i in range(192):
    full = i & 35 == 3
    action = 0
    if full:
        action = 1 if i & 12 else (3 if i < 64 else 2)
    requests = int(full and not i & 16)
    want.append(f"V178_POLL {i} {action} {requests} {17 if action == 2 else 0} {int(i & 47 == 0)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V178_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V178_MISMATCH "+mode+" "+str(got[:4]))
print("V178_OK passes=2 rows=192 hardware=0")
