from pathlib import Path
import sys

want = []
for mask in (2, 8, 10):
    for busy in range(102):
        reads = min(101, busy + 1)
        want.append(f"V135_IDLE {mask} {busy} {reads} {busy*1000} {int(busy<101)} ffffffff")
for cpu in range(8):
    for dma in range(8):
        want.append(f"V135_CNT {cpu} {dma} {(dma-cpu-1)%8}")
for flags in range(16):
    copied = int(flags % 4 == 3)
    want.append(f"V135_RX {flags} 7 {copied} {int(flags==3)} {int(flags%4==1)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V135_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V135_MISMATCH "+mode+" "+str(got[:4]))
print("V135_OK passes=2 rows=386 hardware=0")
