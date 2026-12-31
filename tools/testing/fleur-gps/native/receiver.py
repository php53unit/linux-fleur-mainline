#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Phosh управляет только своим запросом Android. L1 принадлежит mnld."""
import os
import re
import select
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

LXC = ('-P', '/var/lib/waydroid/lxc', '-n', 'waydroid')
APP = 'org.fleur.gnss'
COMPONENT = APP + '/.Feed'
STATE = '/run/fleur-gnss/state.sock'


def run(*argv, stop=False):
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=2)
    # am stopservice может вернуть 255. Остановку подтверждаем через сокет.
    if result.returncode and not (stop and result.returncode == 255):
        raise OSError
    return result.stdout.strip()


def android(tool, *args, stop=False):
    return run('/usr/bin/lxc-attach', *LXC, '--', '/system/bin/' + tool, *args, stop=stop)


def snapshot():
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(1)
        client.connect(STATE)
        data = client.recv(128)
        if not data.startswith((b'on ', b'off ')):
            raise OSError
        return data


def switch(enable, restore=False):
    state = run('/usr/bin/lxc-info', *LXC, '-sH')
    if state == b'FROZEN':
        run('/usr/bin/waydroid', 'container', 'unfreeze')
    elif state != b'RUNNING':
        return b'missing' if enable else b'off'
    if enable:
        if android('getprop', 'sys.boot_completed') != b'1':
            return b'busy'
        if restore and any(android('getprop', 'init.svc.' + s) != b'running'
                           for s in ('mnld', 'vendor.gnss-default')):
            return b'busy'
        pkg = android('dumpsys', 'package', APP)
        uid = os.stat('/run/fleur-gnss/android.sock').st_uid
        if (uid < 10000 or not re.search(rb'(?m)^\s*userId=%d\s*$' % uid, pkg)
                or b'android.permission.ACCESS_FINE_LOCATION: granted=true' not in pkg
                or android('cmd', 'location', 'is-location-enabled', '--user', '0') != b'true'):
            return b'denied'
        android('cmd', 'activity', 'start-foreground-service', '--user', '0', '-n', COMPONENT)
    else:
        android('cmd', 'activity', 'stopservice', '--user', '0', '-n', COMPONENT, stop=True)
    expected = b'on' if enable else b'off'
    for _ in range(20):
        if snapshot().split()[0] == expected:
            return expected
        time.sleep(.1)
    # Если приложение запустилось без рабочего канала, не оставлять его в фоне.
    if enable:
        android('cmd', 'activity', 'stopservice', '--user', '0', '-n', COMPONENT, stop=True)
    return b'error'


EVENTS = Path('/sys/fs/cgroup/lxc.payload.waydroid/cgroup.events')
OWNER = Path('/sys/module/conn405/parameters/gps422_l1')


PREF = Path('/var/lib/fleur-gps/enabled')


def enabled():
    try:
        return PREF.read_bytes() == b'1\n'
    except FileNotFoundError:
        return False


def remember(value):
    # В этом файле только один флаг. Потеря питания не должна оставить
    # частичную запись, которую можно принять за разрешение автостарта.
    if value == enabled():
        return
    with tempfile.NamedTemporaryFile(dir=PREF.parent, delete=False) as temp:
        try:
            temp.write(b'1\n' if value else b'0\n')
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(temp.name, PREF)
            directory = os.open(PREF.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(temp.name).unlink(missing_ok=True)


def network_ready():
    try:
        run('/usr/bin/systemctl', 'is-active', '--quiet', 'fleur-waydroid-cellular.service')
        run('/usr/bin/systemctl', 'is-active', '--quiet', 'waydroid-container.service')
        run('/usr/sbin/iptables-legacy', '-t', 'mangle', '-C', 'FORWARD',
            '-i', 'waydroid0', '-j', 'FLEUR_WD_OUT')
        run('/usr/sbin/ip6tables-legacy', '-t', 'mangle', '-C', 'FORWARD',
            '-i', 'waydroid0', '-j', 'DROP')
        return True
    except (OSError, subprocess.TimeoutExpired):
        return False


class Watch:
    def __init__(self):
        self.pending = False
        self.started = None
        self.opened = False
        self.failed = False
        self.next_epo = 0

    def refresh_epo(self, now):
        if not self.opened or self.failed or now < self.next_epo:
            return
        self.next_epo = now + 900
        # Загрузчик сам проверит L1 и срок прогноза. Не ждём сеть в плитке.
        try:
            run('/usr/bin/systemctl', '--no-block', 'start', 'fleur-epo.service')
        except (OSError, subprocess.TimeoutExpired):
            pass

    def check(self, data):
        if data.startswith(b'off '):
            self.pending = False
            self.started = None
            self.opened = self.failed = False
            self.next_epo = 0
            return data
        now = time.monotonic()
        if self.started is None:
            self.started = now
        # После загрузки DSP исчезновение владельца означает сбой даже
        # при открытом сокете Android. При холодном старте даём время на open.
        if OWNER.read_text().startswith('opened=1 '):
            self.opened = True
            if self.pending:
                remember(True)
                self.pending = False
        elif self.opened or now - self.started >= 20:
            self.failed = True
        if self.failed:
            return b'error'
        # При freeze L1 продолжает слать сообщения. Очереди хватает
        # лишь на несколько секунд. Настройки сна Android не меняем.
        if 'frozen 1' in EVENTS.read_text().splitlines() and snapshot().startswith(b'on '):
            run('/usr/bin/waydroid', 'container', 'unfreeze')
        return data


def command(op, watch=None):
    if op not in (b'view', b'panel', b'status', b'on', b'off', b'restore'):
        return b'error'
    try:
        if op == b'off':
            if watch is not None:
                watch.pending = False
                remember(False)
            return switch(False)
        if op == b'restore':
            if not enabled():
                return b'off'
            if not network_ready() or not OWNER.exists():
                return b'busy'
        data = snapshot()
        if watch is not None:
            data = watch.check(data)
            if data == b'error':
                # Нажатие при сбое снимает зависший запрос без нового запуска.
                if op == b'on':
                    return command(b'off', watch)
                return data
        if op == b'panel':
            return data
        if op == b'view':
            # Старые клиенты определяют наличие координат по числу полей.
            return data.partition(b' | ')[0]
        state = data.split()[0]
        if op in (b'on', b'restore') and state != b'on':
            result = switch(True, restore=op == b'restore')
            if watch is not None:
                watch.pending = result == b'on' and op == b'on'
                if result == b'denied':
                    remember(False)
            return result
        return state
    except (OSError, subprocess.TimeoutExpired):
        return b'error'


def finish_request():
    # Это завершение сеанса, а не нажатие «выкл». PREF не меняем.
    if not enabled() or not snapshot().startswith(b'on '):
        return
    if switch(False) != b'off':
        return
    # mnld сохраняет кэш при последнем запросе. Другие приложения
    # Android вправе удерживать L1, принудительно их не останавливаем.
    for _ in range(30):
        if OWNER.read_text().startswith('opened=0 busy=0'):
            break
        time.sleep(.1)


def shutdown():
    try:
        if run('/usr/bin/systemctl', 'show', '--property=SystemState', '--value') == b'stopping':
            finish_request()
    except (OSError, subprocess.TimeoutExpired):
        # Контейнер или мост могли завершиться раньше нас.
        return


def main():
    if int(os.environ['LISTEN_PID']) != os.getpid() or os.environ['LISTEN_FDS'] != '1':
        raise SystemExit(1)
    server = socket.socket(fileno=3)
    watch = Watch()
    deadline = time.monotonic()
    while True:
        now = time.monotonic()
        if now >= deadline:
            if command(b'status', watch) == b'on':
                watch.refresh_epo(now)
            deadline = now + 2
        if not select.select([server], [], [], max(0, deadline - time.monotonic()))[0]:
            continue
        with server.accept()[0] as client:
            try:
                if struct.unpack('iII', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] != 1000:
                    continue
                client.settimeout(1)
                client.sendall(command(client.recv(16), watch))
            except OSError:
                pass


if __name__ == '__main__':
    if sys.argv[1:] == ['--shutdown']:
        shutdown()
    else:
        main()
