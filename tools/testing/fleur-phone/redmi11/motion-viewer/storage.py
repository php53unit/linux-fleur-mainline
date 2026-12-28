"""Чтение архивов установленной службы Log GPS, только для чтения."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import functools
from math import isfinite
from pathlib import Path
import runpy
import struct
import subprocess

import motion_cache as cache
from application import Track
from fusion import compass_step, good_fixes
from magnetometer import Fields, load_profile
from walking import Walk

LOGS = Path('/var/lib/fleur-gps-log')
DECODER = '/usr/local/lib/fleur-gps/log.py'


@functools.cache
def decoder():
    return runpy.run_path(DECODER)['rows']


def archives(folder=LOGS):
    result = []
    for p in folder.glob('*.flg.zst'):
        try:
            if not p.is_file() or p.is_symlink():
                continue
            stamp = p.stat().st_mtime
            result.append((stamp, p))
        except OSError:
            continue
    return [(p, datetime.fromtimestamp(stamp).strftime('%d.%m  %H:%M:%S'))
            for stamp, p in sorted(result, reverse=True)]


@dataclass(frozen=True)
class Day:
    date: date
    paths: tuple

    def bounds(self):
        # Местные сутки могут длиться 23 или 25 часов.
        return tuple(int(datetime.combine(d, datetime.min.time()).timestamp()) * 10**9
                     for d in (self.date, self.date+timedelta(days=1)))


def unpack(path):
    return subprocess.Popen(['/usr/bin/zstd', '-dcq', '--', str(path)], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)


@functools.lru_cache(maxsize=512)
def boundary_days(path, modified):
    # Последний блок часового файла может заходить за полночь.
    days = set()
    with unpack(path) as proc:
        try:
            previous = None
            for i, row in enumerate(decoder()(proc.stdout)):
                if i >= 400_000:
                    break
                second = row[0]//10**9
                if previous != second:
                    days.add(date.fromtimestamp(second))
                    previous = second
        except (IndexError, ValueError, struct.error, OverflowError):
            pass
    return days


def catalog(folder=LOGS):
    files = archives(folder)
    groups = {}
    for path, _ in reversed(files):
        try:
            modified = path.stat().st_mtime_ns
            try:
                hour = datetime.strptime(path.name[:12], '%Y%m%dT%HZ').replace(tzinfo=timezone.utc)
                stamp = int(hour.timestamp())
            except ValueError:
                stamp = None
            if stamp is None or date.fromtimestamp(stamp) != date.fromtimestamp(stamp+3610):
                days = boundary_days(path, modified)
            else:
                days = {date.fromtimestamp(stamp)}
            for d in days:
                groups.setdefault(d, []).append((stamp or modified//10**9, modified, path))
        except OSError:
            continue
    options = []
    for d in sorted(groups, reverse=True):
        paths = tuple(p for _, _, p in sorted(groups[d]))
        options.append((Day(d, paths), d.strftime('День   %d.%m.%Y')))
    return options + [(p, 'Запись   '+label) for p,label in files]


def coordinate(raw, side):
    degrees, minutes = divmod(float(raw), 100)
    value = degrees + minutes/60
    if not 0 <= minutes < 60 or not 0 <= value <= (90 if side in ('S','N') else 180):
        raise ValueError('Некорректные координаты')
    return -value if side in ('S', 'W') else value


def point(line):
    parts = line.split(',')
    i = 2 if parts[0].endswith('GGA') else 3
    return coordinate(*parts[i:i+2]), coordinate(*parts[i+2:i+4])


def rmc_data(line, utc):
    """Смещение UTC относительно времени записи в секундах и скорость в м/с."""
    fields = line.split(',')
    if not fields[0].endswith('RMC'):
        return None
    try:
        clock, day = fields[1], fields[9]
        if (len(day)!=6 or len(clock)<6 or not (day+clock[:6]).isdigit()
                or (clock[6:] and (clock[6]!='.' or not clock[7:].isdigit()))):
            raise ValueError
        stamp = datetime.strptime(day+clock[:6],'%d%m%y%H%M%S').replace(tzinfo=timezone.utc)
        fraction = float(clock[6:] or 0)
        speed = float(fields[7])*1852/3600 if fields[7] else None
        if speed is not None and not (isfinite(speed) and speed>=0):
            raise ValueError
        return stamp.timestamp()+fraction-utc/1e9, speed
    except (IndexError,ValueError,OverflowError):
        # Координаты остаются на карте даже при повреждении других полей.
        return None,None


def load(source, cancelled=lambda: False, progress=lambda _: None, *, cached=False):
    day = source if isinstance(source, Day) else None
    track = Track(daily=bool(day))
    bounds = day.bounds() if day else None
    keys = []
    for path in day.paths if day else (source,):
        if cancelled():
            return None
        try:
            if cached:
                key = cache.frame_key(path,track,bounds)
                keys.append(key[0])
                frames = cache.name('frames',(path,bounds))
                if cache.restore_frames(frames,track,key):
                    progress(track.duration)
                    continue
                first, event = len(track.times),len(track.events)
            with unpack(path) as proc:
                for i, row in enumerate(decoder()(proc.stdout)):
                    if i >= 400_000:
                        raise ValueError('Слишком длинный архив')
                    if i % 4096 == 0:
                        if cancelled():
                            return None
                        progress(track.duration)
                    utc, boot, tag, x, y, z, u, v, w, fix, line = row
                    if bounds and not bounds[0] <= utc < bounds[1]:
                        continue
                    # Несколько загрузок телефона могут попасть в одни сутки.
                    stamp = utc if day else boot
                    if tag in ('G', '!'):
                        track.append(utc, stamp, gps=True, point=point(line) if fix else None,
                                     rmc=rmc_data(line,utc) if fix else None)
                    else:
                        # Сырые коды fleur-nanohub и масштабы IIO этого телефона.
                        acc = (x*.001, y*.001, z*.001) if x != '' else None
                        gyro = (u*1.33e-7, v*1.33e-7, w*1.33e-7) if u != '' else None
                        track.append(utc, stamp, acc, gyro)
                if proc.wait() != 0:
                    raise ValueError('Ошибка распаковки')
            if cached and cache.stamp(path) == key[0]:
                cache.save_frames(frames,track,key,first,event,cancelled)
        except (IndexError, ValueError, struct.error, OverflowError, OSError):
            track.warning = 'День прочитан частично' if day else 'Архив прочитан частично'
    if track.start is None and track.warning:
        raise ValueError('Повреждённый архив Log GPS')
    if cancelled():
        return None
    saved = None
    if cached and not track.warning:
        summary = cache.name('summary',day.date if day else source)
        identity = (bounds,keys)
        saved = cache.summary(summary,track,identity)
    result = track.finish(cancelled,saved)
    if not result or cancelled():
        return None
    if cached and not track.warning and saved is None:
        cache.save_summary(summary,result,identity,cancelled)
    # Компас пишет отдельный файл. Его обновление не требует пересчёта IMU.
    fields = Fields(result.wall,result.duration)
    result.field_at = fields.at
    profile = load_profile()
    compass = (lambda i:compass_step(result,i,profile)) if profile and fields.blocks else None
    result.walk = Walk(result,result.field_at,compass)
    return result


def previous_fix(source,wall,stride,cancelled=lambda:False,loaded_day=None):
    """Последняя опора строго до открытого файла, в пределах местных суток."""
    if isinstance(source,Day) or source.parent!=LOGS:
        return None
    day = date.fromtimestamp(wall)
    def last(track):
        points = good_fixes(track,stride=stride,cancelled=cancelled)
        for t,point in reversed(points):
            stamp = track.wall+t
            if stamp<wall and date.fromtimestamp(stamp)==day:
                return stamp-wall,point
        return None
    if loaded_day and loaded_day[0].date==day and source in loaded_day[0].paths:
        return last(loaded_day[1])
    for group,_ in catalog(LOGS):
        if not isinstance(group,Day) or group.date!=day or source not in group.paths:
            continue
        # Обычно достаточно одного предыдущего файла. Не держим в памяти
        # все кадры дня ради одной точки. Читаем в фоновом потоке карты.
        for path in reversed(group.paths[:group.paths.index(source)]):
            if cancelled():
                return None
            try:
                track = load(path,cancelled,cached=True)
            except (OSError,ValueError):
                continue
            if track and (fix:=last(track)):
                return fix
        break
    return None
