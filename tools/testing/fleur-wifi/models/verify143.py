from pathlib import Path
import sys

want = []
for mask in range(32):
    missing = [i+1 for i in range(5) if not mask & (1 << i)]
    result = f"{missing[0]} 1 923" if missing else "5 0 123"
    want.append(f"V143_REUSE {mask} {result} 2 2")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V143_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V143_MISMATCH "+mode+" "+str(got[:4]))
print("V143_OK passes=2 rows=32 hardware=0")
