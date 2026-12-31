from pathlib import Path
import sys

want = ["V141_MASK 20000"]
for bits in range(16):
    want.append(f"V141_DMA {bits:x} {bits & 10:x}")
for i, address in enumerate((0x50597100, 0x150597100, 0xffff97100, None)):
    for fault in range(13):
        for gates in (14, 15):
            if address is None or gates != 15:
                fields = f"{-34 if address is None else -16} 0 0 1 0 0 0"
            else:
                low = address & 0xffffffff
                high = address >> 32
                state = "-5 4 0 3 1" if fault else "0 4 1 3 0"
                fields = f"{state} {low:x} {high:x}"
            want.append(f"V141_RX {i} {fault} {gates} {fields}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V141_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V141_MISMATCH "+mode+" "+str(got[:4]))
print("V141_OK passes=2 rows=121 hardware=0")
