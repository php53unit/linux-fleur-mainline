#!/usr/bin/env python3
"""Собирает поставщика MD1 для временной загрузки в работающее ядро."""
import argparse
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--kernel-build", type=Path, required=True)
parser.add_argument("--workdir", type=Path, required=True)
args = parser.parse_args()
source = Path(__file__).resolve().parents[3]
driver = source / "drivers/net/wwan/fleur_ccci"
out = args.workdir.resolve()
out.mkdir(parents=True, exist_ok=True)
if any(out.iterdir()):
    parser.error("workdir должен быть пустым")
for name in ("fleur-md1-board.c", "fleur-md1-clk.c", "fleur-md1-clk.h",
             "fleur-md1-domain.c", "fleur-md1-domain.h", "fleur-md1-pmic.c",
             "fleur-md1-pmic.h", "fleur-platform.h"):
    shutil.copyfile(driver / name, out / name)
(out / "Makefile").write_text(
    "obj-m += fleur-md1-provider.o\n"
    "fleur-md1-provider-y := fleur-md1-board.o fleur-md1-clk.o "
    "fleur-md1-domain.o fleur-md1-pmic.o\n"
    f"ccflags-y += -I{driver}/vendor/include\n", encoding="utf-8")
subprocess.run(["make", "-j4", "-C", str(source),
                "O=" + str(args.kernel_build.resolve()), "ARCH=arm64",
                "CROSS_COMPILE=aarch64-linux-gnu-", "M=" + str(out),
                "modules"], check=True)
