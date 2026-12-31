#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Подготовить отдельный экспериментальный DTB для аудиотранспорта Miel."""
import argparse
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location("inspect_dtb", Path(__file__).with_name("inspect-dtb.py"))
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)


def handle(nodes, path):
    value = nodes[path].get("phandle", nodes[path].get("linux,phandle", b""))
    if len(value) != 4 or not int.from_bytes(value, "big"):
        raise ValueError("нет phandle: " + path)
    return struct.unpack(">I", value)[0]


def build(source, output, dtc, fdtoverlay):
    dt.inspect(source)
    nodes = dt.tree(source.read_bytes())
    if b"xiaomi,miel" not in nodes["/"].get("compatible", b"").split(b"\0"):
        raise ValueError("ожидается Miel")
    for path in (dt.AFE, "/pwrap@1000d000", "/sound", "/mt6366_snd"):
        if nodes.get(path, {}).get("status") != b"disabled\0":
            raise ValueError("ожидается отключённый узел: " + path)
    for path in ("/miel-audio-card", "/miel-mt6366-codec"):
        if path in nodes:
            raise ValueError("аудиопрофиль уже существует")
    top, infra, audio, afe = (handle(nodes, p) for p in (dt.TOP, dt.INFRA, dt.AUDIO, dt.AFE))
    overlay = f'''/dts-v1/;
/plugin/;
/ {{
 fragment@0 {{ target-path = "{dt.AFE}"; __overlay__ {{
  compatible = "xiaomi,miel-mt6781-afe";
  status = "okay";
  #sound-dai-cells = <1>;
  miel,topckgen = <0x{top:x}>;
  miel,infracfg = <0x{infra:x}>;
  miel,audiosys = <0x{audio:x}>;
 }}; }};
 fragment@1 {{ target-path = "/"; __overlay__ {{
  codec_ref: miel-mt6366-codec {{
   compatible = "mediatek,mt6366-sound";
   status = "disabled";
   #sound-dai-cells = <0>;
   mediatek,dmic-mode = <0>;
  }};
  miel-audio-card {{
   compatible = "simple-audio-card";
   simple-audio-card,name = "Miel MT6781";
   #address-cells = <1>; #size-cells = <0>;
   simple-audio-card,dai-link@0 {{ reg = <0>;
    cpu {{ sound-dai = <0x{afe:x} 0>; }};
    codec {{ sound-dai = <&codec_ref>; }};
   }};
   simple-audio-card,dai-link@1 {{ reg = <1>;
    cpu {{ sound-dai = <0x{afe:x} 1>; }};
    codec {{ sound-dai = <&codec_ref>; }};
   }};
  }};
 }}; }};
}};
'''
    with tempfile.TemporaryDirectory() as tmp:
        src, obj, result = (Path(tmp) / n for n in ("audio.dts", "audio.dtbo", "result.dtb"))
        src.write_text(overlay, encoding="utf-8")
        subprocess.run([dtc, "-@", "-Wno-sound_dai_property", "-I", "dts", "-O", "dtb", "-o", obj, src], check=True)
        subprocess.run([fdtoverlay, "-i", source, "-o", result, obj], check=True)
        checked = dt.tree(result.read_bytes())
        codec = handle(checked, "/miel-mt6366-codec")
        if checked[dt.AFE].get("status") != b"okay\0":
            raise ValueError("AFE не включён")
        if checked["/pwrap@1000d000"].get("status") != b"disabled\0":
            raise ValueError("изменено владение PWRAP")
        for i in range(2):
            cpu = f"/miel-audio-card/simple-audio-card,dai-link@{i}/cpu"
            if checked[cpu]["sound-dai"] != struct.pack(">II", afe, i):
                raise ValueError("неверная ссылка AFE")
            path = f"/miel-audio-card/simple-audio-card,dai-link@{i}/codec"
            if checked[path]["sound-dai"] != struct.pack(">I", codec):
                raise ValueError("неверная ссылка кодека")
        with output.open("xb") as f:
            f.write(result.read_bytes())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--dtc", default=os.environ.get("DTC", "dtc"))
    p.add_argument("--fdtoverlay", default=os.environ.get("FDTOVERLAY", "fdtoverlay"))
    args = p.parse_args()
    build(args.source, args.output, args.dtc, args.fdtoverlay)
    print("Экспериментальный DTB подготовлен:", args.output)
