from pathlib import Path
import sys

want = []
for mode, reason in enumerate((0, 1, 2, 1, 0, 1, 2, 1)):
    publish = int(mode < 4 or reason == 0)
    want.append(f"V210_START {mode} {reason} {publish} {int(publish and reason != 0)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V210_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V210_MISMATCH "+mode+" "+str(got[:4]))
print("V210_OK passes=2 rows=8 hardware=0")
