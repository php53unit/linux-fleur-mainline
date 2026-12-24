#!/usr/bin/python3
"""Ручное управление мобильными данными от имени пользователя Phosh."""
import sys

from gi.repository import Gio, GLib

from fleur_state import activate_data, deactivate_data
from fleur_cellular import Unavailable, supports_data

MM = "org.freedesktop.ModemManager1"
PATH = "/org/freedesktop/ModemManager1/Modem/0"


def check(bus, slot, enable):
    def get(iface):
        return bus.call_sync(MM, PATH, "org.freedesktop.DBus.Properties", "GetAll",
                             GLib.Variant("(s)", (MM + ".Modem" + iface,)),
                             None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()[0]

    modem = get("")
    if modem["Plugin"] != "fleur-ccci" or modem["PrimarySimSlot"] != slot:
        return 2
    if not enable:
        return 0 if modem["Bearers"] else 2
    if modem["State"] == 3:
        return 3
    if (modem["Sim"] == "/" or modem["SimSlots"][slot - 1] != modem["Sim"]
            or modem["State"] != 8 or modem["Bearers"]):
        return 4
    network = get(".Modem3gpp")
    if network["RegistrationState"] != 1 or network["PacketServiceState"] != 2:
        return 4
    if not supports_data(slot, modem["AccessTechnologies"], network["OperatorName"]):
        return 5
    return 0


def run(bus, action, slot):
    enable = action != "off"
    error = check(bus, slot, enable)
    if error or action == "check":
        return error
    # Повторная сверка непосредственно перед nmcli закрывает смену SIM во время создания профиля.
    operation = activate_data if enable else deactivate_data
    operation(slot, lambda: check(bus, slot, enable) == 0)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("on", "off", "check") or sys.argv[2] not in ("1", "2"):
        sys.exit(2)
    try:
        sys.exit(run(Gio.bus_get_sync(Gio.BusType.SYSTEM), sys.argv[1], int(sys.argv[2])))
    except (GLib.Error, Unavailable, OSError, KeyError, IndexError, TimeoutError):
        sys.exit(1)
