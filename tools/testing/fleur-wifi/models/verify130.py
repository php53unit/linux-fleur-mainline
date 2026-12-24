from pathlib import Path
import sys

want = []
for word in (0x6781, 0xdead0001, 0xffffffff, 0xdeadfeed):
    for chip in range(4):
        for flags in range(8):
            reads = int(word == 0xdeadfeed and chip != 0)
            failed = reads and chip == 3
            reset = int(failed and not flags)
            fields = (chip, flags, int(not failed), reads, 11*reset, reset, reset, reset)
            want.append(f"V130_ROW {word:x} " + " ".join(map(str, fields)))
for stage in range(4):
    for word in (0x6781, 0xdead0001, 0xffffffff, 0xdeadfeed):
        allow = int((stage, word) == (3, 0x6781))
        want.append(f"V130_END {stage} {word:x} {int(stage==1)} {allow}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V130_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V130_MISMATCH "+mode+" "+str(got[:4]))
print("V130_OK passes=2 rows=144 hardware=0")
