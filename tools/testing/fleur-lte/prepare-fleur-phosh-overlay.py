#!/usr/bin/python3
"""Создать совместимый ресурс шторки для установленного Phosh 0.46."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

RESOURCE = "/mobi/phosh/ui/quick-settings.ui"
SHA256 = "eb10d6583cc7dd190836eff822e199c8f85f5be4ded385c9769f573a3616ef52"


def make_overlay(data):
    root = ET.fromstring(data)
    tile = root.find(".//object[@id='box']/child/object[@class='PhoshQuickSetting']")
    if tile is None or tile.find("./signal[@handler='on_wwan_clicked']") is None:
        raise ValueError("не найдена штатная плитка Cellular")
    pattern = rb'        <child>\n          <object class="PhoshQuickSetting">.*?        </child>\n'
    result, count = re.subn(pattern, b"", data, count=1, flags=re.S)
    if count != 1:
        raise ValueError("не удалось удалить штатную плитку")
    ET.fromstring(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="/usr/libexec/phosh")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = subprocess.check_output(["gresource", "extract", args.binary, RESOURCE])
    if hashlib.sha256(data).hexdigest() != SHA256:
        parser.error("ресурс Phosh изменился, требуется повторная проверка")
    args.output.write_bytes(make_overlay(data))


if __name__ == "__main__":
    main()
