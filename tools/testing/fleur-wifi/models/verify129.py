from pathlib import Path
import sys

want = []
for write in (0, 1):
    for i in range(9):
        for variant in range(4):
            ar = not write and i in (1, 3, 5, 8) and variant % 2 == 0
            aw = write and i in (2, 4, 5, 8) and variant % 2 == 0
            fields = (write, i, variant, write-1, int(i >= 6), variant//2,
                      32*ar, 32*aw, int(aw))
            want.append("V129_ROW " + " ".join(map(str, fields)))
for enabled in (0, 1):
    for value in (0, 0xdead0001, 0xdeadfeed, 0xffffffff):
        for mapped in range(3):
            reads = int(value == 0xdeadfeed and mapped != 0)
            dead = (enabled and value == 0xdead0001) or (reads and mapped == 2)
            want.append(f"V129_HIF {enabled} {value:x} {mapped} {reads} {int(dead)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V129_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V129_MISMATCH "+mode+" "+str(got[:4]))
print("V129_OK passes=2 rows=96 hardware=0")
