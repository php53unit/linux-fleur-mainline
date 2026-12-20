from pathlib import Path
import sys

# До совпадения допустимы четыре ответа, после него хвост произволен.
want = []
for i in range(6):
    ident, suffix = (0x6635, 97) if i % 2 else (0x6631, 0)
    want.append(f"V234_DETECT {i} {ident} {4**i * 5**(5-i)} {suffix}")
want.append(f"V234_DETECT 6 -1 {4**6} 0")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V234_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V234_MISMATCH "+mode+" "+str(got[:4]))
print("V234_OK passes=2 rows=7 hardware=0")
