from pathlib import Path
import sys

want = []
for i in range(256):
    reset = bool(i & 64)
    phase = (i // 2) % 4
    polls = (1, 1, 20000, 20000)[phase] if reset else 0
    timeout = int(reset and phase == 3)
    allowed = int(i in (226, 228, 234, 236))
    want.append(f"V149_ACK {i} a5000011 {1-i%2} ffffffff {polls} "
                f"{timeout} {4 if reset else 0} {allowed}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V149_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V149_MISMATCH "+mode+" "+str(got[:4]))
print("V149_OK passes=2 rows=256 hardware=0")
