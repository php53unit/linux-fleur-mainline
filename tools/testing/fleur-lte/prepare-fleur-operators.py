#!/usr/bin/python3
"""Справочник MCC/MNC для Phosh из локальной базы Debian."""
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from gi.repository import GLib

DATABASE = Path("/usr/share/mobile-broadband-provider-info/serviceproviders.xml")


def networks(root):
    names = defaultdict(set)
    for provider in root.findall("./country/provider"):
        # Приоритет у русского названия, затем у основного имени оператора.
        local = provider.findtext("name[@xml:lang='ru']", namespaces={
            "xml": "http://www.w3.org/XML/1998/namespace"})
        name = (local or provider.findtext("name") or "").strip()
        if not name or len(name) > 64 or not name.isprintable():
            continue
        for network in provider.findall("gsm/network-id"):
            mcc, mnc = network.get("mcc", ""), network.get("mnc", "")
            if len(mcc) == 3 and len(mnc) in (2, 3) and (mcc + mnc).isdigit():
                names[mcc + mnc].add(name)
    # По общему коду нескольких операторов нельзя определить название карты.
    for code, options in sorted(names.items()):
        if len(options) == 1:
            name, = options
            yield code, "МегаФон" if name == "Мегафон" else name


if __name__ == "__main__":
    providers = GLib.KeyFile.new()
    for code, name in networks(ET.parse(DATABASE).getroot()):
        providers.set_string("Networks", code, name)
    data, _ = providers.to_data()
    print(data, end="")
