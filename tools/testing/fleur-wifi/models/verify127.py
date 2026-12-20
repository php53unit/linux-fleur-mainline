from pathlib import Path
import sys
want = []
for on in range(2):
    for m in range(9):
        stuck = not on and 2<=m<=5
        step = m-2 if stuck else (0 if on else 4) if m==6 else 1 if on else 5
        rc = -110 if stuck or m==6 else 0
        path = (0 if m==6 else 4321) if on else int("1234"[:m-1]) if stuck else 1234
        wait = 8 if rc else step if m==1 else 0
        ctrl = 30 if on and m==6 else 13 if on or stuck else 18
        ack = (0x56000 if m in (6,8) else 0) if on else (
            [0,0x40000,0x44000,0x46000][step] if stuck else 0 if m==7 else 0x56000)
        want.append(f"V127_PG {on} {m} {rc} {path} {step} {wait} {ctrl:x} {ack:x}")
for p in range(3):
    for iso in range(2):
        for e in range(5):
            issue = int((p,iso)==(1,0))
            rc = [0,-110,-5,-5,-5][e] if issue else -112
            want.append(f"V127_HIF {p} {iso} {e} {issue} {rc}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V127_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V127_MISMATCH "+mode+" "+str(got[:4]))
print("V127_OK passes=2 rows=48 hardware=0")
