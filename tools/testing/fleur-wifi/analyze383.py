"""Сверка шаблона защиты с полными словами пассивного отчёта v383."""
from hashlib import sha256
from pathlib import Path
import re
import sys

from lk355 import require
from receive345 import valid

path = Path(sys.argv[1])
if path.is_dir():
    path = path / "drivers/clk/mediatek/clk-mt6781-pg.c"
raw = path.read_bytes()
require(sha256(raw).hexdigest() == "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2",
        "clk-mt6781-pg.c")
src = raw.decode("utf-8")
frame = Path(sys.argv[2]).read_bytes().strip()
require(valid(frame), "frame")
words = [int(x, 16) for x in re.search(rb"raw=((?:[0-9a-f]{8}:){7}[0-9a-f]{8})", frame)[1].split(b":")]
prot = (words[0], words[2])
ack = (words[1], words[3])
sta, sta2 = words[5], words[6]

masks = {}
for name, expr in re.findall(r"^#define\s+(\w+)\s+(.*?)(?=\n#define |\n\n)", src, re.M | re.S):
    bits = [int(x) for x in re.findall(r"\(0x1 << (\d+)\)", expr)]
    if bits:
        masks[name] = sum(1 << bit for bit in bits)

domains = {}
for domain, body in re.findall(r"int spm_mtcmos_ctrl_(\w+)\(int state\)\n\{(.*?)\n\}", src, re.S):
    steps = {}
    for reg, name in re.findall(r"spm_write\((INFRA_TOPAXI_PROTECTEN(?:_1)?_(?:SET|CLR)), (\w+)\);",
                                body):
        if not reg.endswith("_SET") or "ACK" in name:
            continue
        bank = 1 if "_1_" in reg else 0
        step = int(re.search(r"_STEP(\d)_", name)[1])
        mask = masks[name]
        steps.setdefault(step, set()).update(
            (bank, bit) for bit in range(32) if mask & (1 << bit))
    if steps:
        domains[domain] = steps

pwr = {name.lower(): int(bit) for name, bit in re.findall(
    r"^#define\s+(\w+)_PWR_STA_MASK\s+\(0x1 << (\d+)\)", src, re.M)}
counts = {"off": 0, "on": 0, "mixed": 0}
lines = []
for domain, steps in sorted(domains.items()):
    bit = pwr[domain]
    on1, on2 = (sta >> bit) & 1, (sta2 >> bit) & 1
    if on1 and on2:
        state = "on"
        expected = 0
    elif not on1 and not on2:
        state = "off"
        expected = None
    else:
        state = "mixed"
        expected = None
    counts[state] += 1
    bits = set().union(*steps.values())
    require(all(not (prot[bank] >> pos & 1) for bank, pos in bits), f"{domain} req")
    if expected is not None:
        for bank, pos in bits:
            require(((ack[bank] >> pos) & 1) == expected, f"{domain} ack")
    elif state == "off":
        for step, step_bits in steps.items():
            value = 1 if step in (1, 4) else 0
            for bank, pos in step_bits:
                require(((ack[bank] >> pos) & 1) == value, f"{domain} step {step}")
    lines.append(f"{domain}:{state}:" +
                 ",".join(f"{step}={''.join(str((ack[b] >> p) & 1) for b, p in sorted(sb))}"
                          for step, sb in sorted(steps.items())))

mapped = {(bank, bit) for steps in domains.values() for bits in steps.values()
          for bank, bit in bits}
unmapped = [(bank, bit) for bank in (0, 1) for bit in range(32)
            if (ack[bank] >> bit) & 1 and (bank, bit) not in mapped]
require(counts["off"] >= 1 and counts["on"] >= 1, "states")
print("V383_LIVE_OK off=%d on=%d mixed=%d unmapped=%d" %
      (counts["off"], counts["on"], counts["mixed"], len(unmapped)))
print(" ".join(lines))
