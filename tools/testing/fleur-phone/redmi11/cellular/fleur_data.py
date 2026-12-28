#!/usr/bin/python3
"""Ручное управление мобильными данными от имени пользователя Phosh."""
import json
import subprocess
import sys
import time

from gi.repository import Gio, GLib

from fleur_state import activate_data, deactivate_data, nm
from fleur_cellular import DATA_PORTS, PORT, Unavailable, supports_attach, supports_data

MM = "org.freedesktop.ModemManager1"
PATH = "/org/freedesktop/ModemManager1/Modem/0"
RFKILL = "org.gnome.SettingsDaemon.Rfkill"


def properties(bus, iface=""):
    return bus.call_sync(MM, PATH, "org.freedesktop.DBus.Properties", "GetAll",
                         GLib.Variant("(s)", (MM + ".Modem" + iface,)),
                         None, Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()[0]


def can_cancel(bus):
    # Выбор SIM мог измениться за время ожидания. Проверяем отсутствие
    # соединения в модеме и в Linux независимо от регистрации новой SIM.
    modem = properties(bus)
    if (modem["Plugin"] != "fleur-ccci" or modem["Bearers"]
            or modem["State"] not in (3, 6, 7, 8)):
        return False
    # Один снимок всех портов, чтобы не делать отдельный вызов ip для каждого CID.
    result = subprocess.run(["/usr/sbin/ip", "-j", "address", "show"],
                            capture_output=True, timeout=3)
    if result.returncode:
        return False
    try:
        links = {link["ifname"]: link["addr_info"] for link in json.loads(result.stdout)}
        return all(links.get(dev) == [] for dev in DATA_PORTS)
    except (ValueError, KeyError, TypeError):
        return False


def check(bus, slot, enable, *, manual=False):
    modem = properties(bus)
    if modem["Plugin"] != "fleur-ccci" or modem["PrimarySimSlot"] != slot:
        return 2
    if not enable:
        return 0 if modem["Bearers"] else 2
    if manual and (modem["Bearers"] or modem["FleurRestoringData"]):
        return 2
    if modem["State"] == 3:
        return 3
    if (modem["Sim"] == "/" or modem["SimSlots"][slot - 1] != modem["Sim"]
            or modem["State"] != 8 or modem["Bearers"]):
        return 4
    network = properties(bus, ".Modem3gpp")
    technology, operator = modem["AccessTechnologies"], network["OperatorName"]
    packet = network["PacketServiceState"]
    # При State=8 и старом отказе PS адаптер подтвердил домашнюю
    # регистрацию голоса. Запрос разрешения возможен только на SIM 2 в 3G.
    reg = network["RegistrationState"]
    if packet == 1 and supports_attach(slot, technology, operator):
        # Не запускаем восстановление при неизвестной регистрации PS.
        # State=8 при reg=4 требует явного CGREG=4 и домашнего CREG в CCCI.
        return 0 if reg in (1, 3) or (manual and reg == 4) else 4
    if reg != 1 or packet != 2:
        return 4
    if not supports_data(slot, technology, operator):
        return 5
    return 0


def blocked():
    # WwanAirplaneMode отражает и обычное выключение GSM. Учитываем общий
    # авиарежим и аппаратные блокировки, которые плашка снимать не должна.
    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    flags = session.call_sync(
        RFKILL, "/org/gnome/SettingsDaemon/Rfkill", "org.freedesktop.DBus.Properties",
        "GetAll", GLib.Variant("(s)", (RFKILL,)), None,
        Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()[0]
    return (flags["AirplaneMode"] or flags["HardwareAirplaneMode"]
            or flags["WwanHardwareAirplaneMode"])


def wait_for_network(bus, slot):
    # На холодном старте SIM 2 искала сеть 77 с. Одно нажатие даёт право
    # включить радио один раз, но не отменять последующее выключение.
    deadline = time.monotonic() + 120
    first = True
    while time.monotonic() < deadline:
        status = check(bus, slot, True, manual=True)
        if status == 2:
            return status
        if blocked():
            return 3
        radio = nm("-t", "radio", "wwan")
        if first and status == 3 and radio == "disabled":
            nm("radio", "wwan", "on")
        elif radio != "enabled":
            return 3
        elif status == 0:
            # После появления SIM NetworkManager ещё может создавать ttyC0.
            devices = nm("-t", "-f", "DEVICE,TYPE,STATE", "device", "status")
            if f"{PORT}:gsm:disconnected" in devices.splitlines():
                return 0
        first = False
        time.sleep(1)
    return status or 4


def run(bus, action, slot):
    enable = action != "off"
    error = (wait_for_network(bus, slot) if action == "on"
             else check(bus, slot, enable, manual=True))
    if error or action == "check":
        return error
    # Повторная сверка непосредственно перед nmcli закрывает смену SIM во время создания профиля.
    def still_wanted():
        return (check(bus, slot, enable, manual=True) == 0 and
                (not enable or (not blocked() and nm("-t", "radio", "wwan") == "enabled")))

    if enable:
        activate_data(slot, still_wanted, can_cancel=lambda: can_cancel(bus))
    else:
        deactivate_data(slot, still_wanted)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("on", "off", "check") or sys.argv[2] not in ("1", "2"):
        sys.exit(2)
    try:
        sys.exit(run(Gio.bus_get_sync(Gio.BusType.SYSTEM), sys.argv[1], int(sys.argv[2])))
    except (GLib.Error, Unavailable, OSError, KeyError, IndexError, subprocess.TimeoutExpired):
        sys.exit(1)
