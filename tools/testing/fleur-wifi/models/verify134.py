from pathlib import Path
import sys

want = []
for i in range(1, 257):
    want.append(f"V134_SEQ {i} {(i+1)%256} {int(i==256)}")
for previous in range(256):
    want.append(f"V134_RST {previous} 1 1")
for flags in range(16):
    want.append(f"V134_ACK {flags} {int(flags in (0, 8))} {int(flags==8)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V134_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V134_MISMATCH "+mode+" "+str(got[:4]))
print("V134_OK passes=2 rows=528 hardware=0")
