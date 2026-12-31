from pathlib import Path
import sys

want = []
for h in range(1, 12):
    for s in range(1, 12):
        total = h + s - 1
        want.append(f"V131_RST {h} {s} {min(total,10)} {min(11-h,s)} {int(total<=10)}")

# Результат, включения, поиски, паузы, режим, освобождения ссылки и семафора.
cases = [
    (0, 0, 0, 0, -1, 0, 1),
    (0, 0, 0, 0, -1, 0, 1),
    (-1, 1, 0, 0, -1, 0, 1),
    (-1, 1, 0, 0, -1, 0, 1),
    (0, 1, 10, 9, 0, 1, 1),
    (-1, 1, 11, 10, -1, 1, 1),
    (-1, 1, 11, 10, -1, 0, 1),
    (-1, 1, 1, 0, 0, 1, 1),
    (0, 1, 1, 0, -1, 1, 1),
    (0, 1, 1, 0, 0, 1, 1),
    (0, 1, 1, 0, 1, 1, 1),
    (0, 1, 1, 0, 3, 1, 1),
]
for i, fields in enumerate(cases):
    want.append(f"V131_END {i} " + " ".join(map(str, fields)))
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V131_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V131_MISMATCH "+mode+" "+str(got[:4]))
print("V131_OK passes=2 rows=133 hardware=0")
