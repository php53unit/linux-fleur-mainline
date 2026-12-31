"""Сопоставление полей EMI с проверенным отчётом без имитации watchdog."""
from pathlib import Path
import sys
from lk355 import require
from receive345 import valid


def observation(line):
    require(valid(line) and line.startswith(b"MIEL375 "), "frame")
    return line.split(b" wdt_mode=")[0]


expected = observation(Path(sys.argv[1]).read_bytes().strip())
for model, apc, gps in [(0, "00000000", "zero"), (1, "00b6da28", "exact"),
                        (2, "80b6da28", "exact")]:
    data = Path(f"model{model}/B.log").read_bytes()
    require(f"V376 model={model} apc18={apc} ".encode() in data and
            f"region=29 range={gps} ".encode() in data, "model")
    frame, = [x for x in data.splitlines() if b" emi=snapshot " in x]
    require(observation(frame) == expected, "snapshot")
print("QEMU_V376_OK models=3 same_observation=1 owner=unknown power=denied")
