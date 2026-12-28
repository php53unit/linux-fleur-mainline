#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Однократное восстановление запроса GPS в графическом сеансе phosh."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def request():
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(7)
        client.connect('/run/fleur-gps.sock')
        client.sendall(b'restore')
        return client.recv(32)


def start_session():
    display = os.environ.get('WAYLAND_DISPLAY', 'wayland-0')
    if not (Path(os.environ['XDG_RUNTIME_DIR']) / display).is_socket():
        return False
    subprocess.run(['/usr/bin/systemd-run', '--user', '--quiet', '--collect',
                    '--unit=fleur-gps-waydroid', '--setenv=WAYLAND_DISPLAY=' + display,
                    '--', '/usr/bin/waydroid', 'session', 'start'], timeout=6, check=True)
    return True


def restore():
    launched = False
    for _ in range(60):
        try:
            result = request()
        # Сокет systemd уже принимает запросы, пока Waydroid ещё запускается.
        except (FileNotFoundError, ConnectionRefusedError, TimeoutError):
            result = b'busy'
        if result in (b'on', b'off', b'denied'):
            return 0
        if result == b'missing' and not launched:
            launched = start_session()
        elif result not in (b'busy', b'missing'):
            return 1
        # Служба повторно читает флаг на каждой попытке. После выключения
        # или отказа доступа повторного запроса на включение не будет.
        time.sleep(2)
    return 1


if __name__ == '__main__':
    sys.exit(restore())
