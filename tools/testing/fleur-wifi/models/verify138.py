from pathlib import Path
import sys

want = []
for i in range(16):
    word = (i % 4) + (65536 if i & 4 else 0)
    enabled, disabled = (word | 2, word & ~2) if i >= 8 else (word, word)
    want.append(f"V138_BIT {i} {enabled:x} {disabled:x}")
for mode, (trace, ack) in enumerate([(1234, "56000"), (1234, "56000"), (1, "0"),
                                    (12, "40000"), (123, "44000"), (1234, "46000"),
                                    (1234, "56000"), (1234, "0")]):
    rc = -110 if 2 <= mode <= 6 else 0
    want.append(f"V138_BUS {mode} {rc} {trace} {ack}")
for done, owners in enumerate(((1, 2), (3, 2), (1, 3), (1, 2))):
    slot = (-16, 0, 1, -16)[done]
    for flags in range(16):
        naive = int(done != 1 and flags % 4 == 3)
        token = flags // 4
        following = owners.index(token) if token in owners else -16
        want.append(f"V138_RX {done} {flags} {slot} {naive} 0 {following}")
for mode in ("slot","duplicate","live"):
    parts = (Path(sys.argv[1])/(mode+".log")).read_text(encoding="utf-8").split("V79_RELEASED ")
    if len(parts)!=(3 if mode=="live" else 1):
        raise SystemExit(mode)
    for i,part in enumerate(parts):
        got = [s for s in part.splitlines() if s.startswith("V138_")]
        if got != (want if mode=="live" and i<2 else []):
            raise SystemExit("V138_MISMATCH "+mode+" "+str(got[:4]))
print("V138_OK passes=2 rows=88 hardware=0")
