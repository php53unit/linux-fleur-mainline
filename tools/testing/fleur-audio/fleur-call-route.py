#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Переключение профиля Miel при активном вызове ModemManager."""
import json
import signal
import subprocess
import time

from gi.repository import Gio, GLib

MM = "org.freedesktop.ModemManager1"
MODEM = "/org/freedesktop/ModemManager1/Modem/0"
VOICE = MM + ".Modem.Voice"
CALL = MM + ".Call"
DEVICE = "alsa_card.platform-miel-audio-card"
PROFILE_CHECK_SECONDS = 5
OUTGOING_PENDING = object()


def profiles(objects):
    for obj in objects:
        info = obj.get("info", {})
        if (obj.get("type") == "PipeWire:Interface:Device" and
                info.get("props", {}).get("device.name") == DEVICE):
            params = info.get("params", {})
            current = params.get("Profile", [])
            choices = params.get("EnumProfile", [])
            by_name = {p.get("name"): p["index"] for p in choices}
            ear = by_name.get("Voice Call (Earpiece, Mic)")
            speaker = by_name.get("Voice Call (Mic, Speaker)")
            if not current or ear is None or speaker is None:
                return None
            index = current[0]["index"]
            normal_ear = by_name.get("HiFi (Earpiece, Mic)")
            normal_speaker = by_name.get("HiFi (Mic, Speaker)")
            if normal_ear is None or normal_speaker is None:
                return None
            # WirePlumber может восстановить голосовой профиль после запуска.
            normal = {ear: normal_ear, speaker: normal_speaker}.get(index, index)
            voice = index if index in (ear, speaker) else ear
            return obj["id"], index, voice, normal, index in (ear, speaker)
    return None


def request(bus, path, iface, method, args, signature):
    return bus.call_sync(MM, path, iface, method, args, GLib.VariantType.new(signature),
                         Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()


def list_calls(bus):
    try:
        calls, = request(bus, MODEM, VOICE, "ListCalls", None, "(ao)")
        return calls
    except GLib.Error as exc:
        if not exc.matches(Gio.dbus_error_quark(), Gio.DBusError.UNKNOWN_METHOD):
            raise
        # GDBus возвращает UnknownMethod и до публикации интерфейса Voice.
        xml, = request(bus, MODEM, "org.freedesktop.DBus.Introspectable",
                       "Introspect", None, "(s)")
        if Gio.DBusNodeInfo.new_for_xml(xml).lookup_interface(VOICE) is not None:
            raise
        return None


def call_property(bus, path, name):
    value, = request(bus, path, "org.freedesktop.DBus.Properties", "Get",
                     GLib.Variant("(ss)", (CALL, name)), "(v)")
    return value


def call_active(bus):
    """None при недоступном модеме, OUTGOING_PENDING до подтверждения набора."""
    try:
        calls = list_calls(bus)
    except GLib.Error as exc:
        missing = (Gio.DBusError.NAME_HAS_NO_OWNER, Gio.DBusError.SERVICE_UNKNOWN,
                   Gio.DBusError.UNKNOWN_OBJECT, Gio.DBusError.UNKNOWN_INTERFACE)
        if any(exc.matches(Gio.dbus_error_quark(), code) for code in missing):
            return None
        raise

    if calls is None:
        return None
    result = False
    for path in calls:
        state = call_property(bus, path, "State")
        if state in (1, 2, 4, 5):  # Набор, гудки, разговор, удержание.
            return True
        # Fleur публикует набор только после ответа на ATD и проверки CLCC.
        if state == 0 and call_property(bus, path, "Direction") == 2:
            result = OUTGOING_PENDING
    return result


def device_profiles():
    data = subprocess.check_output(["pw-dump", DEVICE], timeout=3)
    return profiles(json.loads(data))


def select_profile(device, profile):
    subprocess.run(["wpctl", "set-profile", str(device), str(profile)], check=True, timeout=5)
    print("Маршрут вызова: выбран профиль", profile, flush=True)


def sync_profile(active, saved):
    device = device_profiles()
    if device is None:
        # При перезапуске PipeWire карта временно исчезает и после отбоя.
        return saved

    device_id, current, voice, normal, is_voice = device
    if active:
        if current != voice:
            select_profile(device_id, voice)
        return normal if saved is None else saved

    if is_voice:
        select_profile(device_id, normal if saved is None else saved)
    return None


def main():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    saved = None
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    waiting = False
    next_check = 0
    try:
        while running:
            try:
                active = call_active(bus)
                now = time.monotonic()
                if active is None:
                    # Потеря модема не означает отбой. Сохраняем маршрут вызова.
                    if not waiting:
                        print("Маршрут вызова: ожидание голосового интерфейса", flush=True)
                        waiting = True
                elif active is OUTGOING_PENDING:
                    # Сохраняем выбор звонилки. При отмене сразу проверим карту.
                    next_check = 0
                elif waiting or active != (saved is not None) or now >= next_check:
                    if waiting:
                        print("Маршрут вызова: голосовой интерфейс готов", flush=True)
                        waiting = False
                    saved = sync_profile(active, saved)
                    next_check = now + PROFILE_CHECK_SECONDS
            except GLib.Error as exc:
                # Текст ошибки может содержать данные вызова.
                name = Gio.DBusError.get_remote_error(exc) or f"{exc.domain}/{exc.code}"
                print("Маршрут вызова:", name, flush=True)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print("Маршрут вызова:", type(exc).__name__, flush=True)
            time.sleep(1)
    finally:
        if saved is not None:
            sync_profile(False, saved)


if __name__ == "__main__":
    main()
