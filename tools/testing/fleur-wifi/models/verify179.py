from pathlib import Path
import sys

want = []
for i in range(64):
    called = i % 8 == 1
    trace = ("1234" if called else "134") + ("56" if i & 16 else "6")
    result = ("c0000001" if i & 8 else "0") if called else "ffffffff"
    own = i // 32 if i & 16 else -1
    want.append(f"V179_STOP {i} {trace} {result} 0 {int(not called)} {own}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V179_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V179_MISMATCH "+mode+" "+str(got[:4]))
print("V179_OK passes=2 rows=64 hardware=0")
