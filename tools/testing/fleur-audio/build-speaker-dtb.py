#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Добавить подтверждённые усилители FS1815 к карте Miel."""
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile
import sys

spec = importlib.util.spec_from_file_location("inspect_dtb", Path(__file__).with_name("inspect-dtb.py"))
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)
BUS = "/i2c6@1100d000"
CARD = "/miel-audio-card"
CLOCK = "/miel-i2c6-clock-handoff@10000000"


def build(source, output):
    nodes = dt.tree(source.read_bytes())
    if (b"xiaomi,miel" not in nodes["/"].get("compatible", b"").split(b"\0")
            or nodes[BUS].get("status") != b"disabled\0" or CARD not in nodes
            or CLOCK in nodes):
        raise ValueError("неожиданное дерево Miel")
    pio = int.from_bytes(nodes["/pinctrl"]["phandle"], "big")
    if b"mediatek,mt6781-pinctrl" not in nodes["/pinctrl"]["compatible"].split(b"\0"):
        raise ValueError("неверный контроллер GPIO")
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
  compatible = "mediatek,mt8183-i2c"; status = "okay";
  clocks = <&clock_handoff 0 &clock_handoff 1>;
  clock-names = "main", "dma"; #address-cells = <1>; #size-cells = <0>;
  amp34: fs16xx@34 {{
   compatible = "xiaomi,miel-fs1815", "foursemi,fs16xx";
   fsm,rst-gpio = <&pio 165 0>;
   reg = <0x34>; status = "okay";
  }};
  amp35: fs16xx@35 {{
   compatible = "xiaomi,miel-fs1815", "foursemi,fs16xx";
   fsm,rst-gpio = <&pio 164 0>;
   reg = <0x35>; status = "okay";
  }};
 }}; }};
 fragment@3 {{ target-path = "{BUS}/speaker_amp@34"; __overlay__ {{
  status = "disabled";
 }}; }};
 fragment@2 {{ target-path = "{CARD}"; __overlay__ {{
  simple-audio-card,aux-devs = <&amp34 &amp35>;
  simple-audio-card,widgets = "Speaker", "Speaker";
  simple-audio-card,pin-switches = "Speaker";
  simple-audio-card,routing = "Speaker", "Miel Amp 34",
    "Miel Amp 34", "LINEOUT L", "Speaker", "Miel Amp 35",
    "Miel Amp 35", "LINEOUT L";
 }}; }};
}};
"""
    with tempfile.TemporaryDirectory() as tmp:
        src, obj, dst = (Path(tmp) / n for n in ("speaker.dts", "speaker.dtbo", "speaker.dtb"))
        src.write_text(overlay, encoding="utf-8")
        subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", obj, src], check=True)
        subprocess.run(["fdtoverlay", "-i", source, "-o", dst, obj], check=True)
        result = dst.read_bytes()
        check = dt.tree(result)
        ph = lambda path: int.from_bytes(check[path]["phandle"], "big")
        if (check[BUS + "/speaker_amp@34"].get("status") != b"disabled\0"
                or check[BUS]["clocks"] != struct.pack(">4I", ph(CLOCK), 0, ph(CLOCK), 1)
                or check[CARD]["simple-audio-card,aux-devs"] != struct.pack(
                    ">2I", ph(BUS + "/fs16xx@34"), ph(BUS + "/fs16xx@35"))
                or check["/pwrap@1000d000"] != nodes["/pwrap@1000d000"]):
            raise ValueError("неверные ссылки DTB")
        for addr, pin in ((34, 165), (35, 164)):
            node = check[f"{BUS}/fs16xx@{addr}"]
            if node.get("fsm,rst-gpio") != struct.pack(">3I", pio, pin, 0):
                raise ValueError("неверная линия сброса FS1815")
        with output.open("xb") as f:
            f.write(result)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
