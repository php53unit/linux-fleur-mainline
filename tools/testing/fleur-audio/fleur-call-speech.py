#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Разговорный тракт Miel с MD1 P89. Выбор профиля остаётся у fleur-call-route."""
import fcntl
import os
from pathlib import Path
import pwd
import signal
import stat
import struct
import subprocess
import sys
import time

from gi.repository import Gio, GLib

MM = "org.freedesktop.ModemManager1"
MODEM = "/org/freedesktop/ModemManager1/Modem/0"
P89 = b"[build_ver]=MOLY.LR13.R2.MP.V16.1.P89,"
CARD = "platform-miel-audio-card.Voice_Call__"
SINKS = {"alsa_output." + CARD + s + "__sink" for s in ("Speaker", "Earpiece")}
SOURCE = "alsa_input." + CARD + "Mic__source"
BOX = struct.Struct("<I4HI")
ALIVE = BOX.pack(0xffffffff, 0, 0x2fa0, 5, 0, 0)
OFF = BOX.pack(0xffffffff, 0, 0x2f21, 5, 0, 0)
# Параметры именно P89. Встроенные коэффициенты, 16 кГц, EPL выключен.
# Длина 134 включает внутренний заголовок и 128 байт, без заголовка CCCI.
CONFIG = struct.pack("<6B3H2BH2BH2I12H16HB43x",
                     0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0,
                     0, 0xdabd, 0x7918, 0x2a00, 0x8001, *([0] * 23), 2)
ON = struct.pack("<II7H", 0, 134, 5, 0, 134, 0x2f20, 0xa2a2, 25, 128) + CONFIG


def open_port():
    # Устройство создаётся позже запуска моста. При другой прошивке не пишем.
    user = pwd.getpwnam("phosh")
    for _ in range(100):
        try:
            with open("/proc/ccci_dump", "rb") as dump:
                if any(P89 in line for line in dump):
                    fd = os.open("/dev/ccci_aud", os.O_RDWR | os.O_NONBLOCK |
                                 os.O_CLOEXEC | os.O_NOFOLLOW)
                    break
        except FileNotFoundError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("нет MD1 P89 или ccci_aud")

    # Сбрасываем права до обработки пакетов, доступа к D-Bus и запуска pacat.
    os.setgroups([])
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)
    if os.geteuid() == 0 or not stat.S_ISCHR(os.fstat(fd).st_mode):
        raise RuntimeError("неверный пользователь или порт")
    os.environ.clear()
    os.environ.update(PATH="/usr/bin:/bin", LC_ALL="C", HOME=user.pw_dir,
                      USER="phosh", XDG_RUNTIME_DIR=f"/run/user/{user.pw_uid}")
    return fd


def ready(fd):
    return struct.unpack("<I", fcntl.ioctl(fd, 0x80044301, bytes(4)))[0] == 2


def alive(data):
    if len(data) != 58 or data[30:] != b"\xff" * 28:
        return False
    addr, *fields = struct.unpack_from("<II11H", data)
    return (addr not in (0, 0xffffffff) and
            fields == [58, 4, 0x8000, 42, 0xafa0, 0x1234, 26, 32, 1, 1, 0xaa55, 0x3000])


def acknowledgement(data, expected):
    if len(data) != BOX.size:
        return False
    tag, value, code, channel, _, tail = BOX.unpack(data)
    return (tag, value, code, channel, tail) == (0xffffffff, 0, expected, 4, 0)


def read_packet(fd):
    try:
        data = os.read(fd, 8192)
    except BlockingIOError:
        return None
    if len(data) < 16 or struct.unpack_from("<H", data, 8)[0] != 4:
        raise RuntimeError("неверный пакет ccci_aud")
    return data


def exchange(fd, packet):
    # Повторная отправка при тайм-ауте может затронуть следующий вызов.
    expected = {ALIVE: 0xaf70, ON: 0xaf20, OFF: 0xaf21}[packet]
    if not ready(fd) or os.write(fd, packet) != len(packet):
        raise RuntimeError("ошибка отправки ccci_aud")
    until = time.monotonic() + 3
    while time.monotonic() < until:
        data = read_packet(fd)
        if data is None:
            time.sleep(0.02)
        elif acknowledgement(data, expected):
            print(f"MD1 подтвердил 0x{expected:04x}")
            return
        elif alive(data):
            raise RuntimeError("повторный MD Alive")
    raise RuntimeError(f"нет подтверждения 0x{expected:04x}")


def handshake(fd):
    for _ in range(300):
        if ready(fd):
            data = read_packet(fd)
            if data is not None:
                if not alive(data):
                    raise RuntimeError("ожидался первый MD Alive P89")
                exchange(fd, ALIVE)
                return
        time.sleep(0.2)
    raise RuntimeError("нет нового MD Alive")


def call_id(bus):
    def prop(path, iface, name):
        # Запрашиваем только нужные поля, без номера абонента.
        return bus.call_sync(MM, path, "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", (MM + iface, name)),
                             GLib.VariantType.new("(v)"), Gio.DBusCallFlags.NO_AUTO_START,
                             750, None).unpack()[0]

    states = [(p, prop(p, ".Call", "State")) for p in prop(MODEM, ".Modem.Voice", "Calls")]
    calls = [(p, state) for p, state in states if state != 7]
    if len(calls) != 1 or prop(MODEM, ".Modem", "Plugin") != "fleur-ccci":
        return None
    path, state = calls[0]
    if prop(MODEM, ".Modem", "PrimarySimSlot") != 2 or prop(path, ".Call", "Multiparty"):
        return None
    direction = prop(path, ".Call", "Direction")
    if (direction == 2 and state in (1, 2, 4)) or (direction == 1 and state == 4):
        return path
    return None


def pactl(*args):
    return subprocess.check_output(["pactl", *args], text=True, timeout=1,
                                   stderr=subprocess.DEVNULL).strip()


def endpoints():
    sink = pactl("get-default-sink")
    mic = pactl("get-default-source")
    if sink not in SINKS or mic != SOURCE:
        return None
    if (pactl("get-sink-mute", sink) != "Mute: no" or
            pactl("get-source-mute", mic) != "Mute: no"):
        return None
    return sink, mic


def running():
    for dev in ("pcm1p", "pcm0c"):
        status = Path("/proc/asound/card0", dev, "sub0/status").read_text()
        if status.splitlines()[0].split()[-1] != "RUNNING":
            return False
    return True


class Speech:
    def __init__(self, fd):
        self.fd = fd
        self.workers = []
        self.route = None
        self.sent = False
        self.retry_at = 0

    def stop(self):
        for proc in reversed(self.workers):
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self.workers.clear()
        self.route = None
        if self.sent:
            self.sent = False
            exchange(self.fd, OFF)

    def update(self, bus):
        try:
            call = call_id(bus)
            pair = endpoints() if call else None
        except (GLib.Error, OSError, subprocess.SubprocessError):
            # Вызов мог исчезнуть между чтением списка и свойства.
            self.stop()
            return
        if not pair:
            self.stop()
            return
        if self.route == (call, pair) and running() and all(
                p.poll() is None for p in self.workers):
            return
        self.stop()
        if time.monotonic() < self.retry_at:
            return
        # PCM2 соединяет модем с ADDA напрямую. Без запущенных DL1 и VUL12
        # драйвер оставляет аналоговые каскады выключенными.
        for mode, node in zip(("playback", "record"), pair):
            args = ["pacat", "--" + mode, "--device=" + node, "--raw", "--format=s16le",
                    "--rate=16000", "--channels=2", "--latency-msec=40",
                    "--property=node.dont-reconnect=true", "--property=stream.dont-remix=true",
                    "--stream-name=MielVoice-" + mode]
            with open("/dev/zero", "rb") as zero:
                self.workers.append(subprocess.Popen(
                    args, stdin=zero if mode == "playback" else subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        for _ in range(15):
            if any(p.poll() is not None for p in self.workers):
                break
            if running():
                try:
                    confirmed = call_id(bus) == call and endpoints() == pair
                except (GLib.Error, OSError, subprocess.SubprocessError):
                    break
                if not confirmed:
                    break
                self.sent = True
                exchange(self.fd, ON)
                self.route = call, pair
                return
            time.sleep(0.08)
        self.stop()
        self.retry_at = time.monotonic() + 3
        print("Потоки Voice Call не готовы")


def main():
    fd = open_port()
    speech = Speech(fd)
    try:
        handshake(fd)
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        while True:
            # Уведомления о кодеке не являются ACK и не требуют чтения RAW_AUDIO здесь.
            data = read_packet(fd)
            if data is not None and alive(data):
                raise RuntimeError("сброс MD1")
            speech.update(bus)
            time.sleep(0.35 if speech.route else 0.6)
    finally:
        try:
            speech.stop()
        finally:
            os.close(fd)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main()
