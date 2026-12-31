#!/usr/bin/python3
"""Start GPS for Fleur recordings and recover reported receiver faults."""
import runpy
import socket
import subprocess
import time

LOG = '/run/fleur-gps-log.sock'
GPS = '/run/fleur-gps.sock'
ACTIVE = {b'on', b'wait', b'imu'}


def request(path, op=b'status'):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(12 if op == b'on' else 2)
        client.connect(path)
        client.sendall(op)
        return client.recv(32)


class Recording:
    def __init__(self):
        self.watching = False
        self.restarting = False
        self.remaining = 5
        self.retry = 0
        self.launched = False
        self.ready_deadline = None

    def start_receiver(self, state):
        if state == b'error' and request(LOG) in ACTIVE:
            # The first 'on' may only clear a stuck Android request.
            state = request(GPS, b'on')
            if state == b'off':
                # Keep retrying if the second request times out or returns busy.
                self.restarting = True
        if state == b'off' and request(LOG) in ACTIVE:
            state = request(GPS, b'on')
        return state

    def poll(self):
        if not self.remaining or time.monotonic() < self.retry:
            return
        state = request(GPS)
        if self.watching and not self.restarting and state != b'error':
            # Respect an explicit switch-off during recording.
            if state == b'off':
                self.remaining = 0
            return

        self.remaining -= 1
        self.retry = time.monotonic() + 6
        result = self.start_receiver(state)
        print('GPS:', state, '->', result, flush=True)
        if result in (b'missing', b'busy'):
            # A cold Waydroid boot can outlast the normal retry budget.
            if self.ready_deadline is None:
                self.ready_deadline = time.monotonic() + 120
            if time.monotonic() < self.ready_deadline:
                self.remaining += 1
                if result == b'missing' and not self.launched and request(LOG) in ACTIVE:
                    # Share the session unit and display checks with GPS restore.
                    restore = runpy.run_path('/usr/local/lib/fleur-gps/restore.py')
                    try:
                        self.launched = restore['start_session']()
                    except subprocess.SubprocessError as exc:
                        print('Waydroid:', exc, flush=True)
        elif result == b'denied':
            self.remaining = 0
        elif result == b'on':
            self.ready_deadline = None
            self.restarting = False
            if not self.watching:
                # Separate startup retries from the recovery budget.
                self.watching = True
                self.remaining = 5


def main():
    recording = None
    while True:
        try:
            status = request(LOG)
            if status in (b'off', b'full', b'error'):
                recording = None
            elif status in ACTIVE:
                if recording is None:
                    recording = Recording()
                recording.poll()
        except OSError:
            pass
        time.sleep(3)


if __name__ == '__main__':
    main()
