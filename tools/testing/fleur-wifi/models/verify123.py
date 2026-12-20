from pathlib import Path
import sys

want = []
for stop in range(90):
    idx = 0 if not stop else (stop-1)//2 if stop<=82 else 63 if stop<=84 else 38
    a = 0xa5000081 + 2*idx
    b = 0xdeadbeef if stop<86 else 0x20101 if stop<88 else 0x40301
    reads = min(stop//2,42) + (stop>=87) + (stop>=89)
    for f in range(5 if stop==89 else 1):
        sel = [0xa5010081,0xa5010081,0xa50100cd,0xa50100cf,0xa50100cd][f]
        probe = [0xdeadbeef,0x40301,0xdeadbeef,0x40301,0x40300][f]
        want.append(f"V123_ROW {stop} {f} {reads} {a:x} {b:x} {sel:x} {probe:x} {int(f>=3)} {int(f==0)}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V123_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V123_MISMATCH "+mode+" "+str(got[:4]))
print("V123_OK passes=2 rows=94 hardware=0")
