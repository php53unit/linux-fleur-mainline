from pathlib import Path
import sys

names = ("WIFI_RAM_CODE_soc2_2_2_1.bin", "WIFI_RAM_CODE_soc2_2_2a_1.bin")
want = [f"V237_ECO {i} {int(i == 0)} {name}" for i in range(4) for name in names]
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V237_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V237_MISMATCH "+mode+" "+str(got[:4]))
print("V237_OK passes=2 rows=8 hardware=0")
