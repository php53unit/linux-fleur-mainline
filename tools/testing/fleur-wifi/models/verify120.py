from pathlib import Path
import sys

want = []
for mode,(writes,held,end) in enumerate([(2,1,0),(2,0,0),(2,1,1),(2,0,0),(0,0,0)]):
    for trace,reads in enumerate([1,1,2,2,2,42,42,42]):
        value = "1d1e" if trace < 6 else ("0" if trace == 6 else "ffffffff")
        fields = (mode,trace,writes,held,end,int(trace<6),reads,
                  (0,0,0,0,0,40,41,41)[trace],value)
        want.append("V120_ROW "+" ".join(map(str,fields)))
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V120_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V120_MISMATCH "+mode+" "+str(got[:4]))
print("V120_OK passes=2 rows=40 hardware=0")
