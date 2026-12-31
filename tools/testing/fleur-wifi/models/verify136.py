from pathlib import Path
import sys

want = []
for ready in (0, 1, 2, 19999, 20000, 20001):
    for flags in range(24):
        reset = bool(flags & 2)
        polls = max(1, min(ready, 20000)) if reset else 0
        timeout = int(reset and ready > 20000)
        reg = 0x10080 if ready == 0 or (reset and not timeout) else 0x80
        fields = (ready, flags, int(flags % 2 == 0), polls, max(0, polls-1),
                  timeout, 4 if reset else 0)
        want.append("V136_ROW " + " ".join(map(str, fields)) + f" {reg:x} {int(flags in (12, 13, 14, 15, 20, 21, 22, 23))}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V136_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V136_MISMATCH "+mode+" "+str(got[:4]))
print("V136_OK passes=2 rows=144 hardware=0")
