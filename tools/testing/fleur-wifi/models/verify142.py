from pathlib import Path
import sys

want = []
acks = [1, 2, 8, 0]
for i in range(128):
    state = i // 16 % 4
    advance = i >= 64 and bool(i & (1 << state))
    ack = acks[state] if advance else 0
    trace = [0, 123, 0, 445][state] if advance else 0
    want.append(f"V142_STEP {i} {(state + advance) % 4} {ack} {trace}")
for i in range(5):
    rings = 923 if i == 1 else 123
    for j in range(4):
        trace = [0, rings, rings, rings * 1000 + 445][j]
        if i == j + 2:
            trace = 67
        timer = 10000 if j < 3 else 0
        want.append(f"V142_SEQ {i} {j} {(j+1)%4} {acks[j]} {timer} {int(j<3)} {trace}")
        if i == j + 2:
            break
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V142_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V142_MISMATCH "+mode+" "+str(got[:4]))
print("V142_OK passes=2 rows=142 hardware=0")
