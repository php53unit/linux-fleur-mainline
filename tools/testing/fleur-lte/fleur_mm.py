#!/usr/bin/env python3
"""Временный адаптер CCCI для Phosh и NetworkManager, только системная шина."""
from concurrent.futures import Future, ThreadPoolExecutor
import os
import re
import pwd
import signal
import subprocess
import sys
import threading

from gi.repository import Gio, GLib

from fleur_cellular import ATError, APNS, DEV, PORT, Unavailable, at, open_port, running
from fleur_slots import SlotRadio
from fleur_sms import DATABASE, Receiver
import fleur_sms_send as outgoing
import fleur_state as prefs

MM = "org.freedesktop.ModemManager1"
NM = "org.freedesktop.NetworkManager"
ROOT = "/org/freedesktop/ModemManager1"
MODEM, BEARER = ROOT + "/Modem/0", ROOT + "/Bearer/0"
SIMS = (ROOT + "/SIM/0", ROOT + "/SIM/1")
M, G, S = MM + ".Modem", MM + ".Modem.Modem3gpp", MM + ".Modem.Simple"
B, I = MM + ".Bearer", MM + ".Sim"
OM, PROP = "org.freedesktop.DBus.ObjectManager", "org.freedesktop.DBus.Properties"
V = GLib.Variant

# Минимальный контракт libmm-glib 1.24. Идентификаторы абонента не запрашиваем.
PROPERTIES = {
    MM: "Version:s",
    M: ("Sim:o SimSlots:ao PrimarySimSlot:u Bearers:ao SupportedCapabilities:au "
        "CurrentCapabilities:u MaxBearers:u MaxActiveBearers:u MaxActiveMultiplexedBearers:u "
        "Manufacturer:s Model:s Revision:s DeviceIdentifier:s Device:s Physdev:s Drivers:as "
        "Plugin:s PrimaryPort:s Ports:a(su) UnlockRequired:u UnlockRetries:a{uu} "
        "State:i StateFailedReason:u AccessTechnologies:u SignalQuality:(ub) "
        "PowerState:u SupportedModes:a(uu) CurrentModes:(uu) SupportedIpFamilies:u"),
    G: "RegistrationState:u OperatorName:s OperatorCode:s PacketServiceState:u Pco:a(ubay) InitialEpsBearer:o",
    I: "Active:b OperatorName:s SimType:u",
    B: ("Interface:s Connected:b Suspended:b Ip4Config:a{sv} Ip6Config:a{sv} "
        "IpTimeout:u BearerType:u Properties:a{sv}"),
}
METHODS = {
    OM: {"GetManagedObjects": ("", "a{oa{sa{sv}}}")},
    M: {"Enable": ("b", ""), "SetPowerState": ("u", ""), "ListBearers": ("", "ao"),
        "SetPrimarySimSlot": ("u", "")},
    S: {"Connect": ("a{sv}", "o"), "Disconnect": ("o", ""), "GetStatus": ("", "a{sv}")},
}
TYPES = {iface: dict(word.split(":") for word in props.split())
         for iface, props in PROPERTIES.items()}


def properties(state):
    ip = {"method": V("u", 0)}
    if state.ip:
        source, dns = state.ip
        ip = {"method": V("u", 2), "address": V("s", source), "prefix": V("u", 32),
              "dns1": V("s", dns)}
    slots = ["/", "/"]
    if state.sim:
        slots[state.slot - 1] = SIMS[state.slot - 1]
    obj = {
        ROOT: {MM: {"Version": "1.24.0-fleur"}, OM: {}},
        MODEM: {
            M: dict(Sim=slots[state.slot - 1], SimSlots=slots,
                    PrimarySimSlot=state.slot, Bearers=[BEARER] if state.ip else [],
                    SupportedCapabilities=[12], CurrentCapabilities=12, MaxBearers=1,
                    MaxActiveBearers=1, MaxActiveMultiplexedBearers=0,
                    Manufacturer="MediaTek", Model="MT6781 MD1", Revision="",
                    DeviceIdentifier="fleur-md1", Device="fleur-md1",
                    Physdev=os.path.realpath("/sys/class/net/" + DEV),
                    Drivers=["fleur_ccci"], Plugin="fleur-ccci", PrimaryPort=PORT,
                    Ports=[(PORT, 3), (DEV, 2)], UnlockRequired=1 if state.sim else 0,
                    UnlockRetries={}, State=state.number, StateFailedReason=0,
                    AccessTechnologies=state.technology, SignalQuality=state.quality,
                    PowerState=3 if state.power else 2, SupportedModes=[(14, 0)],
                    CurrentModes=(14, 0), SupportedIpFamilies=1),
            G: dict(RegistrationState=state.reg, OperatorName=state.operator,
                    OperatorCode="", PacketServiceState=2 if state.attached else 1,
                    Pco=[], InitialEpsBearer="/"),
            S: {},
        },
        **{path: {I: dict(Active=path in slots,
                          OperatorName=state.operator if path in slots else "", SimType=1)}
           for path in SIMS},
        BEARER: {B: dict(Interface=DEV, Connected=bool(state.ip), Suspended=False,
                         Ip4Config=ip, Ip6Config={"method": V("u", 0)}, IpTimeout=30,
                         BearerType=1, Properties={"apn": V("s", APNS[state.slot]), "ip-type": V("u", 1),
                                                  "allow-roaming": V("b", False)})}
    }
    return {p: {i: {k: V(TYPES[i][k], v) for k, v in props.items()}
                for i, props in interfaces.items()} for p, interfaces in obj.items()}


def interface(name):
    xml = [f'<node><interface name="{name}">']
    for prop, sig in TYPES.get(name, {}).items():
        xml.append(f'<property name="{prop}" type="{sig}" access="read"/>')
    for method, (arg, reply) in METHODS.get(name, {}).items():
        xml.append(f'<method name="{method}">')
        if arg:
            xml.append(f'<arg type="{arg}" direction="in"/>')
        if reply:
            xml.append(f'<arg type="{reply}" direction="out"/>')
        xml.append("</method>")
    if name == M:
        xml.append('<signal name="StateChanged"><arg type="i"/><arg type="i"/><arg type="u"/></signal>')
    if name == OM:
        xml.append('<signal name="InterfacesAdded"><arg type="o"/><arg type="a{sa{sv}}"/></signal>'
                   '<signal name="InterfacesRemoved"><arg type="o"/><arg type="as"/></signal>')
    xml.append("</interface></node>")
    return Gio.DBusNodeInfo.new_for_xml("".join(xml)).interfaces[0]


class Bridge:
    def __init__(self, bus, radio, pool, is_ready=running, store=None, restore=None):
        self.bus, self.radio, self.pool = bus, radio, pool
        self.is_ready = is_ready
        self.store = store
        self.sms = Receiver(radio) if store and DATABASE.is_file() else None
        self.restore = restore
        self.syncing = bool(restore)
        self.state = radio.snapshot()
        self.values = properties(self.state)
        self.busy = False
        self.polling = False
        self.pending = None
        self.errors = 0
        self.done = False
        self.loop = GLib.MainLoop()
        self.sender = None
        self.interfaces = {}
        for path, interfaces in self.values.items():
            for iface in interfaces:
                spec = self.interfaces[iface] = interface(iface)
                bus.register_object(path, spec, self.call, self.get, None)

    def get(self, conn, sender, path, iface, name):
        return self.values[path][iface][name]

    def publish(self, state):
        before, previous = self.state, self.values
        self.state, self.values = state, properties(state)
        for path, interfaces in self.values.items():
            for name, props in interfaces.items():
                delta = {k: v for k, v in props.items() if v != previous[path][name][k]}
                if delta:
                    self.bus.emit_signal(None, path, PROP, "PropertiesChanged",
                                         V("(sa{sv}as)", (name, delta, [])))
        if before.number != state.number:
            self.bus.emit_signal(None, MODEM, M, "StateChanged",
                                 V("(iiu)", (before.number, state.number, 0)))

    def is_nm(self, sender):
        try:
            reply = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                       "org.freedesktop.DBus", "GetNameOwner", V("(s)", (NM,)),
                                       GLib.VariantType.new("(s)"), Gio.DBusCallFlags.NONE, 2000, None)
            return reply.unpack()[0] == sender
        except GLib.Error:
            return False

    def slot_authorized(self, sender):
        # Правило системной шины действует только для phosh. Проверяем и живого отправителя.
        try:
            uid, = self.bus.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "GetConnectionUnixUser", V("(s)", (sender,)), GLib.VariantType.new("(u)"),
                Gio.DBusCallFlags.NONE, 2000, None).unpack()
            if uid != pwd.getpwnam("phosh").pw_uid:
                return False
            return subprocess.run(
                ["/usr/bin/pkcheck", "--action-id", MM + ".Device.Control",
                 "--system-bus-name", sender], timeout=3, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except (GLib.Error, OSError, subprocess.TimeoutExpired, KeyError):
            return False

    def call(self, conn, sender, path, iface, method, params, inv):
        if iface == OM and method == "GetManagedObjects":
            return inv.return_value(V("(a{oa{sa{sv}}})", ({MODEM: self.values[MODEM]},)))
        if iface == M and method == "ListBearers":
            return inv.return_value(V("(ao)", ([BEARER] if self.state.ip else [],)))
        if iface == S and method == "GetStatus":
            data = self.values[MODEM][M]
            return inv.return_value(V("(a{sv})", ({"state": data["State"],
                                                  "signal-quality": data["SignalQuality"],
                                                  "access-technologies": data["AccessTechnologies"]},)))
        select_slot = iface == M and method == "SetPrimarySimSlot"
        if select_slot and not self.slot_authorized(sender):
            return inv.return_dbus_error(MM + ".Error.Core.Unauthorized", "Active Phosh required")
        if not select_slot and not self.is_nm(sender):
            return inv.return_dbus_error(MM + ".Error.Core.Unauthorized", "NetworkManager only")
        if self.busy:
            # При совпадении нажатия с фоновым опросом дождёмся конца AT-ответа.
            if self.polling and self.pending is None:
                self.pending = (conn, sender, path, iface, method, params, inv)
                return
            return inv.return_dbus_error(MM + ".Error.Core.InProgress", "CCCI busy")
        args = params.unpack()
        if select_slot:
            return self.submit(lambda: self.radio.select(args[0]), inv, action="slot")
        if iface == M and method == "Enable":
            return self.submit(lambda: self.radio.enable(args[0]), inv, action="radio")
        if iface == M and method == "SetPowerState" and args[0] in (2, 3):
            return self.submit(lambda: self.radio.enable(args[0] == 3), inv, action="radio")
        if iface == S and method == "Connect":
            return self.submit(lambda: self.radio.connect(args[0]), inv, True, "connect")
        if iface == S and method == "Disconnect" and args[0] in ("/", BEARER):
            return self.submit(self.radio.disconnect, inv, action="disconnect")
        inv.return_dbus_error(MM + ".Error.Core.Unsupported", "Unsupported")

    def submit(self, job, inv=None, connect=False, action=None):
        self.busy = True
        self.polling = inv is None

        def worker():
            if not self.is_ready():
                raise Unavailable("MD1 not ready")
            return job()

        def finish(future):
            self.busy = self.polling = False
            try:
                state = future.result()
                self.publish(state)
                if self.sms and action == "radio" and not state.power:
                    self.sms.attempted = False
                    self.sms.previous.clear()
                self.errors = 0
                if action and self.store and not self.syncing:
                    # Отключение служб при завершении системы не меняет выбор пользователя.
                    if not ((action == "disconnect" or (action == "radio" and not state.power))
                            and prefs.stopping()):
                        self.store.save(prefs.updated(self.store.load(), state, action))
                if inv is not None:
                    inv.return_value(V("(o)", (BEARER,)) if connect else V("()", ()))
            except Exception as exc:
                # Не журналируем AT-команды, номера, APN и содержимое исключений модема.
                reason = str(exc) if isinstance(exc, Unavailable) else type(exc).__name__
                if isinstance(exc, ATError):
                    command = re.search(r"AT\+[A-Z0-9]+", str(exc))
                    if command:
                        kind = "rejected" if str(exc).startswith("модем отклонил ") else "timeout"
                        code = getattr(exc, "code", None)
                        detail = str(code) if isinstance(code, int) and 0 <= code <= 99999 else "-"
                        print("CCCI AT:", command.group(), kind, "code=" + detail, flush=True)
                print("CCCI:", reason, flush=True)
                if inv is not None:
                    inv.return_dbus_error(MM + ".Error.Core.Failed", reason)
                else:
                    self.errors += 1
                if self.radio.desynced or self.errors >= 3 or not self.is_ready():
                    self.stop()
            if self.pending is not None:
                request, self.pending = self.pending, None
                if self.done:
                    request[-1].return_dbus_error(MM + ".Error.Core.Failed", "CCCI unavailable")
                else:
                    # Повторно проверяем текущего владельца имени NetworkManager.
                    self.call(*request)
            return False

        self.pool.submit(worker).add_done_callback(lambda future: GLib.idle_add(finish, future))

    def start_restore(self, connection, name):
        if not self.restore:
            return
        target = self.restore

        def work():
            try:
                if self.store.load() != target:
                    raise Unavailable("preferences changed")
                prefs.sync_wwan(target)
                error = False
            except Exception:
                error = True
            GLib.idle_add(self.restore_synced, error)

        threading.Thread(target=work, daemon=True).start()

    def restore_synced(self, error):
        # Восстанавливаем выбор радио и SIM. Данные запускаются только по нажатию.
        self.syncing = False
        self.restore = None
        if error:
            print("Не удалось восстановить состояние WWAN", flush=True)
        return False

    def poll(self):
        if not self.busy:
            self.submit(self.sms.poll if self.sms else self.radio.snapshot)
        return not self.done

    def sms_dispatch(self, request):
        future = Future()

        def begin():
            if self.done or self.busy or not self.is_ready():
                future.set_result({"state": "unavailable", "sent": 0, "total": 0})
                return False
            self.busy = True
            task = self.pool.submit(outgoing.send, self.radio, request["slot"],
                                    request["number"], request["body"])

            def finish():
                self.busy = False
                try:
                    result = task.result()
                except Exception:
                    # Часть могла уйти до ошибки проверки канала.
                    result = {"state": "unknown", "sent": 0, "total": 0}
                future.set_result(result)
                if self.radio.desynced:
                    self.stop()
                return False

            task.add_done_callback(lambda _: GLib.idle_add(finish))
            return False

        GLib.idle_add(begin)
        return future

    def stop(self, *args):
        self.done = True
        self.loop.quit()
        return False

    def run(self):
        flags = Gio.BusNameOwnerFlags.DO_NOT_QUEUE
        owner = Gio.bus_own_name_on_connection(self.bus, MM, flags, self.start_restore, self.stop)
        if self.sms:
            self.sender = outgoing.Server(self.sms_dispatch)
            self.sender.start()
            self.poll()
        GLib.timeout_add_seconds(15, self.poll)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.stop)
        try:
            self.loop.run()
        finally:
            if self.sender:
                self.sender.close()
            Gio.bus_unown_name(owner)


def main():
    fd = open_port()
    try:
        store = prefs.Store()
        target = store.load()
        radio = SlotRadio(at["AT"](fd), initial_slot=target.slot if target else 1)
        if target:
            try:
                prefs.restore_radio(radio, target)
            except Exception:
                if radio.desynced:
                    raise
                print("Не удалось восстановить радио или SIM", flush=True)
                target = None
        if target is None and store.load() is None:
            # При первом запуске не принимаем неизвестный активный PDP за выбор пользователя.
            initial = radio.snapshot()
            try:
                if initial.power:
                    radio.require_inactive()
                store.save(prefs.Preference(initial.power, initial.slot, False))
            except Unavailable:
                print("Исходный выбор не сохранён, состояние PDP неизвестно", flush=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            bridge = Bridge(Gio.bus_get_sync(Gio.BusType.SYSTEM), radio, pool, store=store, restore=target)
            bridge.run()
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("CCCI startup:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
