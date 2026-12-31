"""Drive the Miel GNSS daemon inside a private Linux network namespace."""
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import DAEMON, LINKER, LIBS, PRELOAD

TO_MNL = b'\0mtk_hal2mnl'.ljust(108, b'\0')
TO_HAL = b'\0mtk_mnl2hal'.ljust(108, b'\0')
INIT = struct.pack('<ii', 1, 101)
MODE = struct.pack('<7iB', 1, 108, 0, 0, 1000, 0, 0, 0)
START = struct.pack('<iif', 1, 102, 1.4)
STOP = struct.pack('<ii', 1, 103)
NMEA = re.compile(rb'\$G[PN](?:GGA|RMC),[ -~]{1,115}?\*[0-9a-fA-F]{2}')


def launch(test):
    root = Path(__file__).resolve().parent/'runtime'
    mounts = [] if test else ['--dev-bind', '/dev/stpgps', '/dev/stpgps',
                              '--bind', '/var/lib/fleur-mnld', '/data/vendor/gps']
    return subprocess.Popen([
        '/usr/bin/bwrap', '--die-with-parent', '--ro-bind', root, '/',
        '--unshare-pid', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/data',
        '--dir', '/data/vendor/gps', '--dir', '/data/agps_supl', *mounts,
        '--clearenv', '--setenv', 'LD_LIBRARY_PATH', LIBS,
        '--setenv', 'LD_PRELOAD', '/properties.so:' + PRELOAD, LINKER, DAEMON])


def start(sock, proc):
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError('mnld exited during startup')
        try:
            sock.sendto(INIT, TO_MNL)
            break
        except ConnectionRefusedError:
            time.sleep(.1)
    else:
        raise TimeoutError('mnld not ready')
    sock.sendto(MODE, TO_MNL)
    sock.sendto(START, TO_MNL)


def main(test=False):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    sock.bind(TO_HAL)
    sock.settimeout(.5)
    proc = launch(test)
    try:
        start(sock, proc)
        if test:
            print('mnld accepted init, mode and start', flush=True)
            end = time.monotonic()+4
        else:
            relay = socket.socket(socket.AF_UNIX)
            relay.settimeout(1)
            relay.connect('/run/fleur-gnss/android.sock')
            bridge = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            bridge.setblocking(False)
        while proc.poll() is None:
            if test and time.monotonic() >= end:
                return
            try:
                packet = sock.recv(65536)
            except TimeoutError:
                continue
            if test:
                print('HAL event', len(packet), packet[:8].hex())
                continue
            for line in NMEA.findall(packet):
                relay.sendall(line+b'\r\n')
            try:
                bridge.sendto(packet, '/run/fleur-waygps/events')
            except OSError:
                # Android disconnection must never interrupt Linux logging.
                pass
        raise RuntimeError('mnld exited')
    finally:
        try:
            sock.sendto(STOP, TO_MNL)
            time.sleep(.5)
        except OSError:
            pass
        if proc.poll() is None:
            proc.kill()
        proc.wait()


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main(sys.argv[1:] == ['--test'])
