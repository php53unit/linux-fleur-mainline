#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Подготовить DTB для чтения ID усилителя на Miel."""
import argparse
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location("inspect_dtb", Path(__file__).with_name("inspect-dtb.py"))
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)
BUS = "/i2c6@1100d000"
AMP = BUS + "/speaker_amp@34"


def build(source, output):
    nodes = dt.tree(source.read_bytes())
    if b"xiaomi,miel" not in nodes["/"].get("compatible", b"").split(b"\0"):
        raise ValueError("ожидается Miel")
    if nodes[BUS].get("status") != b"disabled\0" or nodes[AMP].get("reg") != struct.pack(">I", 0x34):
        raise ValueError("неожиданная конфигурация I2C6")
    if "/miel-i2c6-clock-handoff@10000000" in nodes or BUS + "/miel-fs1815-id@35" in nodes:
        raise ValueError("диагностика уже добавлена")
    overlay = f"""/dts-v1/;
/plugin/;
/ {{
 fragment@0 {{ target-path = "/"; __overlay__ {{
  #address-cells = <2>; #size-cells = <2>;
  clock_handoff: miel-i2c6-clock-handoff@10000000 {{
   compatible = "xiaomi,miel-i2c6-clock-handoff";
   reg = <0 0x10000000 0 0x1000  0 0x10001000 0 0x1000
          0 0x11017000 0 0x1000  0 0x1000c000 0 0x1000>;
   #clock-cells = <1>;
  }};
 }}; }};
 fragment@1 {{ target-path = "{BUS}"; __overlay__ {{
  compatible = "mediatek,mt8183-i2c";
  status = "okay";
  clocks = <&clock_handoff 0 &clock_handoff 1>;
  clock-names = "main", "dma";
  #address-cells = <1>; #size-cells = <0>;
  speaker_amp@34 {{ compatible = "xiaomi,miel-fs1815-id"; reg = <0x34>; }};
  miel-fs1815-id@35 {{
   compatible = "xiaomi,miel-fs1815-id"; reg = <0x35>; status = "okay";
  }};
 }}; }};
}};
"""
    with tempfile.TemporaryDirectory() as tmp:
        src, obj, dst = (Path(tmp) / name for name in ("id.dts", "id.dtbo", "id.dtb"))
        src.write_text(overlay, encoding="utf-8")
        subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", obj, src], check=True)
        subprocess.run(["fdtoverlay", "-i", source, "-o", dst, obj], check=True)
        result = dst.read_bytes()
        check = dt.tree(result)
        ph = int.from_bytes(check["/miel-i2c6-clock-handoff@10000000"]["phandle"], "big")
        if (not ph or check[BUS]["clocks"] != struct.pack(">4I", ph, 0, ph, 1)
                or check[AMP]["compatible"] != b"xiaomi,miel-fs1815-id\0"
                or check[BUS]["reg"] != nodes[BUS]["reg"]
                or check[BUS]["interrupts"] != nodes[BUS]["interrupts"]
                or check["/pwrap@1000d000"] != nodes["/pwrap@1000d000"]):
            raise ValueError("проверка DTB не пройдена")
        with output.open("xb") as f:
            f.write(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    build(args.source, args.output)
