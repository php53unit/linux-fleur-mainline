from pathlib import Path
import sys

want = []
for i in range(256):
    irq, mask = i % 4, i // 4 % 8
    passes = (3 if i >= 128 else 1) if mask else int(bool(irq))
    calls = 0 if i // 32 % 4 in (2, 3) else passes
    trace = ""
    for n in range(calls):
        active = mask | (irq if n == 0 else 0)
        trace += ("", "2", "1", "12")[active % 4]
    want.append(f"V172_IST {i} {passes} {calls} {trace or '0'}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V172_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V172_MISMATCH "+mode+" "+str(got[:4]))
print("V172_OK passes=2 rows=256 hardware=0")
