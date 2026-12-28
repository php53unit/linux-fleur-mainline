"""Socket-activated Phosh GPS control for the standalone Linux provider."""
import os
from pathlib import Path
import select
import socket
import struct
import subprocess
import time

OWNER = Path('/sys/module/conn405/parameters/gps422_l1')
TRANSPORT = OWNER.with_name('gps412_state')
PREF = Path('/var/lib/fleur-gps/enabled')


def running():
    return OWNER.read_text().startswith('opened=1 ')


def blocked():
    return 'blocked:' in TRANSPORT.read_text()


def remember(enable):
    temp = PREF.with_suffix('.new')
    temp.write_text('1\n' if enable else '0\n')
    temp.replace(PREF)


def snapshot():
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
        s.settimeout(1)
        s.connect('/run/fleur-gnss/state.sock')
        return s.recv(128)


def switch(enable):
    subprocess.run(['/usr/bin/systemctl', 'start' if enable else 'stop',
                    'fleur-mnld.service'], check=True, timeout=7)


class Receiver:
    started = None
    next_epo = 0

    def command(self, op):
        if op == b'off':
            remember(False)
            switch(False)
            self.started = None
            return b'off'
        if op == b'restore':
            if not PREF.exists() or PREF.read_bytes() != b'1\n':
                return b'off'
            op = b'on'
        if op not in (b'on', b'view', b'panel', b'status'):
            return b'error'
        if op == b'on' and blocked():
            return b'error'
        state = snapshot()
        if state.startswith(b'on ') and running():
            if time.monotonic() >= self.next_epo:
                self.next_epo = time.monotonic() + 900
                subprocess.run(["/usr/bin/systemctl", "--no-block", "start", "fleur-epo.service"], timeout=2)
            self.started = None
            if op == b'panel':
                return state
            if op == b'view':
                return state.partition(b' | ')[0]
            return b'on'
        if self.started is not None:
            if blocked() or time.monotonic() - self.started > 25:
                switch(False)
                self.started = None
                return b'error'
            return b'busy'
        if op != b'on':
            if state.startswith(b'on '):
                return b'error'
            return b'off 0' if op in (b'panel',b'view') else b'off'
        switch(True)
        remember(True)
        self.started = time.monotonic()
        for _ in range(15):
            time.sleep(.1)
            if running() and snapshot().startswith(b"on "):
                self.started = None
                return b"on"
        return b'busy'


def main():
    if os.environ.get('LISTEN_PID') != str(os.getpid()) or os.environ.get('LISTEN_FDS') != '1':
        raise RuntimeError('require fleur-gps.socket')
    server = socket.socket(fileno=3)
    receiver = Receiver()
    while True:
        try:
            if not select.select([server],[],[],2)[0]:
                receiver.command(b"status")
                continue
            with server.accept()[0] as client:
                client.settimeout(1)
                if struct.unpack('iII',client.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1] == 1000:
                    client.sendall(receiver.command(client.recv(16)))
        except (OSError,subprocess.SubprocessError) as exc:
            print(exc, flush=True)


if __name__ == '__main__':
    main()
