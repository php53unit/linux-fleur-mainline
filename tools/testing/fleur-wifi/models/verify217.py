from pathlib import Path
import sys

# Пары для D0 и D3 при лимите 0/1 и пустом/непустом статусе.
cases = ["0 00000000", "0 c0010011", "1 c0010013", "0 c0010011",
         "0 00000000", "0 c0010011", "1 00000000", "0 c0010011"]
want = [f"V217_D3 {i} {cases[i % 8]} {i // 8}" for i in range(16)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V217_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V217_MISMATCH "+mode+" "+str(got[:4]))
print("V217_OK passes=2 rows=16 hardware=0")
