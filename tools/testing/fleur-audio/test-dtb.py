#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка чтения аудиопрофиля DTB на синтетическом дереве."""
import argparse
import importlib.util
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument("--dtc", default="dtc")
args = p.parse_args()
spec = importlib.util.spec_from_file_location("inspect_dtb", Path(__file__).with_name("inspect-dtb.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fixture = '''/dts-v1/;
/ {
 mt6781-afe-pcm@11210000 {
  compatible = "mediatek,mt6781-sound"; status = "disabled";
  pinctrl-names = "aud_dat_mosi_on", "aud_dat_mosi_off",
    "aud_dat_miso0_on", "aud_dat_miso0_off",
    "aud_dat_miso1_on", "aud_dat_miso1_off";
 };
 topckgen@10000000 { compatible = "syscon"; };
 infracfg_ao@10001000 { compatible = "syscon"; };
 audio@11210000 { compatible = "syscon"; };
 pwrap@1000d000 { status = "disabled"; };
 mt6366_snd { status = "disabled"; };
};
'''
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    src, dtb = d / "in.dts", d / "in.dtb"
    for valid, content in ((True, fixture), (False, fixture.replace('"aud_dat_miso1_on"', '"missing"'))):
        src.write_text(content, encoding="utf-8")
        subprocess.run([args.dtc, "-Wno-unit_address_vs_reg", "-I", "dts", "-O", "dtb", "-o", dtb, src], check=True)
        try:
            result = module.inspect(dtb)
        except ValueError:
            if valid:
                raise
        else:
            assert valid and result == {"afe": "disabled", "pwrap": "disabled", "codec": "disabled"}
print("MIEL_AUDIO_DTB_OK")
