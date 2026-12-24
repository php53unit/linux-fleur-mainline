"""Сверяем v373 с проверенным в v372 ядром и деревом v367."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import entries, unpack
from lk355 import require
from ready352 import PINS

image = Path(sys.argv[1]).read_bytes()
prior = Path(sys.argv[2]).read_bytes()
build = Path(sys.argv[3])
for version, data in ((367, prior), (373, image)):
    require(sha256(data).hexdigest() == PINS[version], str(version))
kernel, ram, dt = unpack(image)
old_kernel, _, old_dt = unpack(prior)
require(kernel == old_kernel, "kernel")
require(dt == old_dt.replace(b" panic=0 ", b" panic=5 "), "DT")
node = "/toprgu@10007000"
props = subprocess.check_output(["fdtget", "-p", "-", node], input=dt[64:]).decode().split()
require(not {"interrupts", "interrupts-extended", "interrupt-map"}.intersection(props), "IRQ")
config = (build / ".config").read_text().splitlines()
require("# CONFIG_WATCHDOG_SYSFS is not set" in config, "sysfs")
files, _ = entries(gzip.decompress(ram))
for name in ("init", "check-memory", "diag344", "usb-diag"):
    require(b"/dev/watchdog" not in files[name][1], name)

# Хеши исходников фиксируются в watchdog372.py. Различаем ping и запуск.
src = build / "source/drivers/watchdog"
core = (src / "watchdog_dev.c").read_text()
start = core.split("static int watchdog_start(", 1)[1].split("\n}", 1)[0]
branch = start.split("if (watchdog_hw_running(wdd) && wdd->ops->ping)", 1)[1]
running, fresh = branch.split("} else {", 1)
require("__watchdog_ping(wdd)" in running and "wdd->ops->start(wdd)" in fresh, "start")
driver = (src / "mtk_wdt.c").read_text()
ops = driver.split("struct watchdog_ops mtk_wdt_ops = {", 1)[1].split("};", 1)[0]
require(".get_timeleft" not in ops and "mtk_wdt_ping" in ops, "ops")
print("V374_MTK_OK irq_dt=absent sysfs=off timeleft=absent inherited=ping mode=unknown")
