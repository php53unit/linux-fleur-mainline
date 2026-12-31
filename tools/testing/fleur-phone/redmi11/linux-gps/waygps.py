"""Proxy vendor events to the stock GNSS HAL in Waydroid's network namespace."""
import os
import socket
import struct
import subprocess
import time
from pathlib import Path

EVENTS = '/run/fleur-waygps/events'
CONTROL = b'\0mtk_hal2mnl'.ljust(108,b'\0')
HAL = b'\0mtk_mnl2hal'.ljust(108,b'\0')


def join():
    pid = subprocess.check_output(['/usr/bin/lxc-info','-P','/var/lib/waydroid/lxc',
                                   '-n','waydroid','-pH'],timeout=2).strip()
    if not pid.isdigit() or int(pid) <= 1:
        return None
    ns = Path('/proc')/pid.decode()/'ns/net'
    if ns.stat().st_ino == os.stat('/proc/self/ns/net').st_ino:
        return None
    with ns.open('rb') as fd:
        os.setns(fd.fileno(), os.CLONE_NEWNET)
    return ns


def serve(ns):
    # Bind the command endpoint before Android initializes its GNSS HAL.
    # Keep Android stop/start requests local to Android.
    cmd = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    cmd.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    cmd.bind(CONTROL)
    events = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    events.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    Path(EVENTS).unlink(missing_ok=True)
    events.bind(EVENTS)
    os.chown(EVENTS, 1021, -1)
    os.chmod(EVENTS, 0o600)
    import select
    output = None
    while ns.exists():
        for s in select.select([cmd,events],[],[],1)[0]:
            data, anc, flags, _ = s.recvmsg(65536, socket.CMSG_SPACE(12))
            if flags or not anc or anc[0][:2] != (socket.SOL_SOCKET,socket.SCM_CREDENTIALS):
                continue
            pid, uid, gid = struct.unpack('iII',anc[0][2])
            if s is cmd:
                if uid != 1000 or len(data)<8:
                    continue
                try:
                    if not os.readlink(f'/proc/{pid}/exe').endswith('/fleur-hidl421'):
                        continue
                except OSError:
                    continue
                op = struct.unpack_from('<ii',data)
                if op == (1,102):
                    output = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                    try:
                        output.connect(HAL)
                    except OSError:
                        output = None
                elif op in ((1,103),(1,104)):
                    output = None
                continue
            if uid == 1021 and output:
                try:
                    output.send(data, socket.MSG_DONTWAIT)
                except BlockingIOError:
                    continue
                except OSError:
                    output = None


if __name__ == '__main__':
    while True:
        try:
            ns = join()
        except (OSError,subprocess.SubprocessError):
            ns = None
        if ns:
            serve(ns)
            break
        time.sleep(2)
