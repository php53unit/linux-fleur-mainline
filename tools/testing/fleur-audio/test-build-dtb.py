#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument("--dtc", default="dtc")
p.add_argument("--fdtoverlay", default="fdtoverlay")
args = p.parse_args()
spec = importlib.util.spec_from_file_location("build_dtb", Path(__file__).with_name("build-dtb.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fixture = '''/dts-v1/;
/ {
 compatible = "xiaomi,miel";
 mt6781-afe-pcm@11210000 {
  compatible = "mediatek,mt6781-sound"; phandle = <1>; status = "disabled";
  pinctrl-names = "aud_dat_mosi_on", "aud_dat_mosi_off",
   "aud_dat_miso0_on", "aud_dat_miso0_off",
   "aud_dat_miso1_on", "aud_dat_miso1_off";
 };
 topckgen@10000000 { compatible = "syscon"; phandle = <2>; };
 infracfg_ao@10001000 { compatible = "syscon"; phandle = <3>; };
 audio@11210000 { compatible = "syscon"; phandle = <4>; };
 pwrap@1000d000 { status = "disabled"; };
 sound { status = "disabled"; };
 mt6366_snd { status = "disabled"; };
};
'''
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    src, dtb, out = (d / name for name in ("in.dts", "in.dtb", "out.dtb"))
    src.write_text(fixture, encoding="utf-8")
    subprocess.run([args.dtc, "-Wno-unit_address_vs_reg", "-I", "dts", "-O", "dtb",
                    "-o", dtb, src], check=True)
    module.build(dtb, out, args.dtc, args.fdtoverlay)
    try:
        module.build(dtb, out, args.dtc, args.fdtoverlay)
    except FileExistsError:
        pass
    else:
        raise AssertionError("перезаписан существующий DTB")
    out.unlink()
    src.write_text(fixture.replace('"xiaomi,miel"', '"other,board"'), encoding="utf-8")
    subprocess.run([args.dtc, "-Wno-unit_address_vs_reg", "-I", "dts", "-O", "dtb",
                    "-o", dtb, src], check=True)
    try:
        module.build(dtb, out, args.dtc, args.fdtoverlay)
    except ValueError:
        pass
    else:
        raise AssertionError("принята другая плата")
print("MIEL_AUDIO_OVERLAY_OK")
