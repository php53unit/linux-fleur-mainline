#!/usr/bin/python3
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


def call_active(bus):
    def request(path, iface, method, args, signature):
        return bus.call_sync(MM, path, iface, method, args, GLib.VariantType.new(signature),
                             Gio.DBusCallFlags.NO_AUTO_START, 1000, None).unpack()

    calls, = request(MODEM, VOICE, "ListCalls", None, "(ao)")
    for path in calls:
        state, = request(path, "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", (CALL, "State")), "(v)")
        if state in (4, 5):
            return True
    return False


def device_profiles():
    data = subprocess.check_output(["pw-dump"], timeout=3)
    return profiles(json.loads(data))


def select_profile(device, profile):
    subprocess.run(["wpctl", "set-profile", str(device), str(profile)], check=True, timeout=5)
    print("Маршрут вызова: выбран профиль", profile, flush=True)


def main():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    saved = None
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def restore():
        nonlocal saved
        if saved is None:
            return
        device = device_profiles()
        if device and device[4]:
            select_profile(device[0], saved)
        saved = None

    initialized = False
    try:
        while running:
            try:
                active = call_active(bus)
                if active and saved is None:
                    device = device_profiles()
                    if device:
                        if device[1] != device[2]:
                            select_profile(device[0], device[2])
                        saved = device[3]
                elif not active:
                    if saved is not None:
                        restore()
                    elif not initialized:
                        device = device_profiles()
                        if device:
                            if device[4]:
                                select_profile(device[0], device[3])
                            initialized = True
            except (GLib.Error, OSError, ValueError, subprocess.SubprocessError) as exc:
                print("Маршрут вызова:", type(exc).__name__, flush=True)
            time.sleep(1)
    finally:
        restore()


if __name__ == "__main__":
    main()
