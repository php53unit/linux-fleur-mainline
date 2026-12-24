"""Сверка передачи watchdog в архивном LK и конкретной сборке v367."""
import gzip
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from boot352 import entries, unpack
from lk355 import inspect_lk, require
from ready352 import PINS

lk = Path(sys.argv[1]).read_bytes()
image = Path(sys.argv[2]).read_bytes()
build = Path(sys.argv[3])
inspect_lk(lk)
require(sha256(image).hexdigest() == PINS[367], "v367")
for pc, code in {
    0x5d802: "46f005060a207b441a60c9f80060fff7f4fe",
    0x5d520: "4ff4e042c1f20002136823f0010343f008531360",
    0x5d55e: "224a6b46284621467a44e2f752fb009b002818bf002b2edd",
    0x5d5d4: "084870217844e0f739fcf3e7",
    0x28a90: "34f014fa1e2034f0b1fd34f0bdfd",
    0x5d5fc: "054bc00247f2040240f00801c1f200027b44186011607047",
    0x5d618: "47f2080341f67112c1f200031a607047",
}.items():
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))
require(lk.startswith(b"apwdt_en\0", 0x5d56a + unpack_from("<I", lk, 0x5d5e8)[0]), "apwdt_en")

kernel, ram, dt = unpack(image)
require(gzip.decompress(kernel) == (build / "arch/arm64/boot/Image").read_bytes(), "kernel")
config = (build / ".config").read_text().splitlines()
for option in ("MEDIATEK_WATCHDOG=y", "WATCHDOG_HANDLE_BOOT_ENABLED=y",
               "WATCHDOG_OPEN_TIMEOUT=0", "PANIC_TIMEOUT=0"):
    require("CONFIG_" + option in config, option)
for option in ("SOFTLOCKUP_DETECTOR", "HARDLOCKUP_DETECTOR"):
    require(f"# CONFIG_{option} is not set" in config, option)
for path, digest in {
    "drivers/watchdog/mtk_wdt.c": "a1eeb13375e5c3996d8eac615f460a9be4e45df425cf21fe6a80c50a7b723b82",
    "drivers/watchdog/watchdog_dev.c": "07e4291f639506d558d9eaf0176f7b901ab132580f1800c58dc2340c70814bf2",
    "kernel/panic.c": "6133c21b613e404cc7ed0318f65e6077440f834106ec93d5ff70e5a1dba6dcde",
}.items():
    require(sha256((build / "source" / path).read_bytes()).hexdigest() == digest, path)


def prop(*args):
    return subprocess.check_output(["fdtget", *args], input=dt[64:]).decode().strip()


node = "/toprgu@10007000"
require(prop("-", node, "compatible") == "mediatek,mt6785-wdt", "compatible")
require(prop("-", node, "status") == "okay" and prop("-tu", "-", node, "timeout-sec") == "30", "DT")
require("apwdt_en" not in prop("-p", "-", node).split(), "DT apwdt_en")
# Загрузчик может изменить командную строку. Проверяем только два входных источника.
for args in (image[64:576].split(b"\0")[0].decode(), prop("-", "/chosen", "bootargs")):
    require({"panic=0", "watchdog.open_timeout=0"} <= set(args.split()), "bootargs")
files, _ = entries(gzip.decompress(ram))
for name in ("init", "check-memory", "diag344", "usb-diag"):
    require(b"/dev/watchdog" not in files[name][1], name)
print("V372_WDT_OK timeout_sec=30 hw_running=unknown panic=0 open_timeout=0")
