from pathlib import Path
import sys

want = []
for i in range(108):
    cut = min(i, 53)
    words = [offset + 65536 * (cut < n) for n, offset in
             ((1, 0), (50, 0x29c), (51, 0x2d8), (52, 0x2dc))]
    words.append(128 if cut < 53 else 64)
    want.append(f"V153_SNAP {i} 53 " + " ".join(f"{w:x}" for w in words))
for i in range(64):
    want.append(f"V153_B {i} {i%2} {i//2%2} {int(i%16 >= 12)} {int(12 <= i < 16)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V153_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V153_MISMATCH "+mode+" "+str(got[:4]))
print("V153_OK passes=2 rows=172 hardware=0")
