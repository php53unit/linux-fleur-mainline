from pathlib import Path
import sys

want = []
for hooks in range(2):
    for f in range(8):
        path = 5 if f&1 else 50
        off = -5 if f&1 else (-22 if f&4 else 0)
        reset = 123456789 if hooks else 15679
        rc = (0,-5,-110,-115)[f&3]
        want.append(f"V126_PWR {hooks} {f} {path} {off} {reset} {rc} 0")
for m in range(4):
    for cut in range(11):
        done = [5,(cut+1)//2,cut//2,cut//2][m]
        want.append(f"V126_HIF {m} {cut} {done} {int(m>=2 and cut%2==1)} {int(m==0)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V126_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V126_MISMATCH "+mode+" "+str(got[:4]))
print("V126_OK passes=2 rows=60 hardware=0")
