from pathlib import Path
import sys

want = []
for i in range(256):
    result = i % 128 if i % 128 < 8 else -11
    want.append(f"V159_OBS {i} {i//128} {result}")
for i, addr in enumerate(("1020800c", "10208010", "1020801c")):
    want.append(f"V159_REG {i} {addr}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V159_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V159_MISMATCH "+mode+" "+str(got[:4]))
print("V159_OK passes=2 rows=259 hardware=0")
