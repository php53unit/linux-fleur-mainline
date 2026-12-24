from pathlib import Path
import sys

want = []
for i in range(128):
    route = i % 8
    if route in (1, 5, 7):
        split = route == 7
        addr = "100012fc" if split else "10208000"
        status = 64 if i & 8 else 0
        control = (64 if i & 16 else 0) if split else status
        config = (0x6005, 0x6035, 0x6007, 0x6037)[i // 32]
        fields = f"0 {addr} {status:x} {control:x} {config:x}"
    else:
        fields = f"{-19 if route == 3 else -12} 0 0 0 0"
    want.append(f"V157_MAP {i} {fields}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V157_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V157_MISMATCH "+mode+" "+str(got[:4]))
print("V157_OK passes=2 rows=128 hardware=0")
