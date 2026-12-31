from pathlib import Path
import sys

cases = ("0 0 0", "0 3 1", "3 0 0", "3 3 1",
         "0 0 0", "0 0 0", "3 3 1", "3 3 1")
want = [f"V218_ACPI {i} {row}" for i, row in enumerate(cases)]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V218_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V218_MISMATCH "+mode+" "+str(got[:4]))
print("V218_OK passes=2 rows=8 hardware=0")
