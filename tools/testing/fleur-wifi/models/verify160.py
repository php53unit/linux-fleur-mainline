from pathlib import Path
import sys

want = ["V160_CTRL 10001d04"]
for index in range(15):
    want.append(f"V160_WORD {index} {0x10001d08 + index*4:x}")
for i in range(256):
    words = 15 if i % 16 in (1, 3, 5, 6, 7) else 0
    evidence = i % 2 if i % 32 < 8 else -11
    want.append(f"V160_BUS {i} {words} {evidence} {i//32%2} {i//64%2}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V160_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V160_MISMATCH "+mode+" "+str(got[:4]))
print("V160_OK passes=2 rows=272 hardware=0")
