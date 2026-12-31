from pathlib import Path
import sys

want = []
for busy in range(102):
    polls = min(busy, 100)
    want.append(f"V137_SER {busy} {polls} {polls*10} 1")
for fault in range(3):
    region = ("0 0 18 0 0 0 0" if fault == 1 else
              f"100000000 1005fffff 18 5 1 {int(fault==0)} 1")
    for flags in range(16):
        want.append(f"V137_WLAN {fault} {flags} {flags%2} 0 0 {region}")
        want.append(f"V137_FREE {fault} {flags} {flags//2}")
for flags in range(16):
    payload = int(flags in (4, 6, 12, 14))
    done = int(flags in (8, 9, 12, 13))
    want.append(f"V137_LATE {flags} {payload} {done} {int(flags==12)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V137_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V137_MISMATCH "+mode+" "+str(got[:4]))
print("V137_OK passes=2 rows=214 hardware=0")
