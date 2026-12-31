from pathlib import Path
import sys

want = []
for i in range(5):
    for m in range(5):
        held = int(m!=1)
        entered = i+1 if m in (0,3,4) else 0
        rc = (0,-1,0,-5,0)[m]
        want.append(f"V125_ROW {i} {m} {rc} {held} {entered} {held} 0 {int(m==4)}")
want.append("V125_QUEUE first other next")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V125_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V125_MISMATCH "+mode+" "+str(got[:4]))
print("V125_OK passes=2 rows=25 queues=1 hardware=0")
