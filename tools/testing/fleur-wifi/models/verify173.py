from pathlib import Path
import sys

want = []
for i in range(128):
    wakes = (1 + i // 64) if i % 4 == 3 else 0
    events = ("1" if i & 4 else "") + ("2" if wakes or i & 8 else "")
    trace = "3" * len(events) if i & 48 else events
    want.append(f"V173_RFB {i} {wakes} {int(len(events) == 2)} {trace or '0'} {int(bool(i & 16))}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V173_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V173_MISMATCH "+mode+" "+str(got[:4]))
print("V173_OK passes=2 rows=128 hardware=0")
