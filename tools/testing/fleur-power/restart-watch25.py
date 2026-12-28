#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Одно суточное окно на Miel A. Только измерения и фиксированные коды."""
import errno
import os
from pathlib import Path
import re
import signal
import time

ROOT = Path('/var/lib/fleur-restart-watch')
LIMIT = 1_950_000
DAY = 86400
CODES = {
    'panic': rb'Kernel panic|Oops:|Unable to handle kernel|fatal exception|kernel BUG|SError Interrupt',
    'lock': rb'soft lockup|hard LOCKUP|blocked for more than|rcu: .*stall|rcu: .*detected',
    'wdt': rb'watchdog.*(expired|timeout|bark|reset|failed)',
    'pm': rb'PM: (suspend|hibernation|Preparing system|resume)',
    'disk': rb'I/O error|EXT4-fs error|ufshcd.*(fail|timeout|reset)',
    'radio': rb'(ccci|conn405|stp|wmt|wlan).*(failed|timeout|assert|overflow)',
    'power': rb'miel-(charger|freq|lvts|pwrap).*(error=[1-9-]|failed|timeout|limited=1)',
    'hot': rb'critical temperature|overheat|thermal shutdown',
    'oom': rb'Out of memory:|oom-kill:|Killed process [0-9]+',
    'shutdown': rb'reboot:|Power down|Restarting system|systemd-shutdown',
    'display': rb'(drm|display|mediatek-dsi).*(fail|timed out|timeout)',
    'fs_recovery': rb'EXT4-fs .*recovery (complete|required)',
}
PATTERN = re.compile(b'|'.join(b'(?P<'+k.encode()+b'>'+v+b')' for k,v in CODES.items()), re.I)


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ''


def number(path):
    try:
        return int(read(path))
    except ValueError:
        return -999


def collect():
    b = '/sys/class/power_supply/miel_battery/'
    temps = {read(d/'type'): number(d/'temp') for d in Path('/sys/class/thermal').glob('thermal_zone*')}
    mem = re.search(r'MemAvailable:\s+(\d+)', read('/proc/meminfo'))
    return (number('/sys/class/power_supply/miel_usb/online'),
            *(number(b+n) for n in ('capacity','voltage_now','current_now','temp')),
            temps.get('miel_a55', -1), temps.get('miel_a76', -1),
            int(read('/sys/class/drm/card1-DSI-1/enabled') == 'enabled'),
            int(mem[1]) if mem else -1, number('/sys/fs/ext4/sdc59/errors_count'),
            number('/sys/power/suspend_stats/success'), number('/sys/power/suspend_stats/fail'),
            *(number('/sys/devices/system/cpu/cpufreq/policy%d/scaling_cur_freq' % n) for n in (0, 6)))


def category(record):
    priority, _, rest = record.partition(b',')
    # Только ядро (facility 0). Строки и их аргументы никогда не копируем.
    if not priority.isdigit() or int(priority) > 7:
        return None
    msg = rest.partition(b';')[2]
    if int(priority) > 4 and not msg.startswith((b'PM:', b'reboot:', b'EXT4-fs')):
        return None
    match = PATTERN.search(msg[:480])
    return match.lastgroup if match else None


def events(fd):
    tags = set()
    if fd is None:
        return tags
    for _ in range(4096):
        try:
            tag = category(os.read(fd, 8192))
        except BlockingIOError:
            break
        except OSError as e:
            if e.errno == errno.EPIPE:
                tags.add('overrun')
                continue
            tags.add('kmsg_error')
            break
        if tag:
            tags.add(tag)
    return tags


def allowed(start, wall, elapsed):
    # Не продлеваем наблюдение, если часы переведены назад или вперёд.
    return start > 0 and start <= wall < start + DAY and 0 <= elapsed < DAY


def append(out, tag, *values):
    line = (' '.join(map(str, (int(time.time()), round(uptime(), 2), tag, *values)))+'\n').encode('ascii')
    if out.tell() + len(line) > LIMIT:
        return False
    out.write(line)
    out.flush()
    os.fdatasync(out.fileno())
    return True


def uptime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def finish():
    # Без start systemd пропустит службу на следующих загрузках.
    (ROOT/'start').replace(ROOT/'done')


def main():
    args = read('/proc/cmdline').split()
    if ('androidboot.slot_suffix=_a' not in args or
            b'xiaomi,miel' not in Path('/proc/device-tree/compatible').read_bytes().split(b'\0') or
            not os.uname().version.startswith('#18 ')):
        return
    start = number(ROOT/'start')
    initial = uptime()
    remaining = start + DAY - time.time()
    if not allowed(start, time.time(), 0):
        if (ROOT/'start').exists():
            finish()
        return
    reason = next((i.partition('=')[2] for i in args if i.startswith('androidboot.bootreason=')), '')
    if reason not in ('lk_crash','reboot_longkey','wdt','watchdog','kernel_panic','power_key',
                      'reboot','normal','hard_reset','rtc','power_on','cold','usb'):
        reason = 'other'
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    try:
        fd = os.open('/dev/kmsg', os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        fd = None
    with (ROOT/'events').open('ab') as out:
        if not append(out, 'start', read('/proc/sys/kernel/random/boot_id')[:8], reason, int(fd is not None)):
            finish()
            return
        nxt = last_error = -30
        pending = set()
        while not stopping:
            t = uptime()
            if not allowed(start, time.time(), t-initial) or t-initial >= remaining:
                append(out, 'expired')
                finish()
                return
            pending.update(events(fd))
            if pending and (t-last_error >= 10 or pending & {'panic', 'shutdown', 'hot'}):
                if not append(out, 'err', *sorted(pending)):
                    finish()
                    return
                pending.clear()
                last_error = t
            if t >= nxt:
                if not append(out, 'sample', *collect()):
                    finish()
                    return
                nxt = t + 10
            time.sleep(2)
        append(out, 'term', *sorted(pending))


if __name__ == '__main__':
    main()
