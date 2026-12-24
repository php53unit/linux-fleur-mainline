from pathlib import Path
import sys

want = []
for conditional in (0, 1):
    for step, handled in enumerate((1, 1, 1, 2)):
        eoi = handled + int(not conditional and step > 0)
        want.append(f"V187_EOI {conditional} {step} 0 {handled} {eoi}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V187_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V187_MISMATCH "+mode+" "+str(got[:4]))
print("V187_OK passes=2 rows=8 hardware=0")
