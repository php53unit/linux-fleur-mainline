from pathlib import Path
import sys

want = ["V140_POOL 1536"]
for slot in range(8):
    for gates in range(16):
        for fault in range(4):
            valid = 1 <= slot <= 6 and gates == 15
            result = "-16 0 1 0 0 0 0"
            if valid:
                base = 0x597100 + (slot-1)*61696
                tail = ("15 16 0", "0 0 1", "15 0 1", "15 16 1")[fault]
                result = f"{-5 if fault else 0} {0 if fault else slot} {1+(1<<slot)} {base:x} {tail}"
            want.append(f"V140_RX {slot} {gates} {fault} {result}")
for slot in range(1, 7):
    start = 0x597100 + (slot-1)*0xf100
    want.append(f"V140_CHAIN {slot} {(2<<slot)-1:x} {start:x} {start+256:x} {start+0xe200:x}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V140_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V140_MISMATCH "+mode+" "+str(got[:4]))
print("V140_OK passes=2 rows=519 hardware=0")
