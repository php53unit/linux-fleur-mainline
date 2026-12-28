"""Личная запись магнитного поля NanoHub в часы работы Log GPS."""
from bisect import bisect_right
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import socket
from struct import Struct
import time

IIO = Path('/sys/bus/iio/devices')
DATA = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'fleur-motion'/'compass'
PROFILE = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config')/'fleur-motion'/'compass.json'
LOG = '/run/fleur-gps-log.sock'
RECORD = Struct('<Qfff')
SECOND = 10**9
HOUR = 3600*SECOND
FRESH = SECOND//4
LIMIT = 4*1024**2


def load_profile(path=PROFILE):
    """Личная поправка для направления. Единицы исходного архива сохраняются."""
    try:
        if path.is_symlink() or path.stat().st_size>4096:
            return None
        data = json.loads(path.read_text(encoding='utf-8'))
        offset = tuple(float(v) for v in data['offset'])
        radius = float(data['radius'])
        if (data['device']=='fleur-nanohub' and len(offset)==3
                and all(abs(v)<10000 for v in offset) and 0<radius<10000):
            return offset,radius
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        pass
    return None


def device(root=IIO):
    for path in root.glob('iio:device*'):
        try:
            if ((path/'name').read_text().strip() == 'fleur-nanohub'
                    and all((path/('in_magn_'+key)).is_file()
                            for key in ('x_raw','y_raw','z_raw','scale'))):
                return path
        except OSError:
            continue
    return None


def read_field(path):
    try:
        # В IIO магнитный масштаб задан в гауссах, в архиве храним мкТл.
        scale = 100*float((path/'in_magn_scale').read_text())
        field = tuple(int((path/f'in_magn_{axis}_raw').read_text())*scale for axis in 'xyz')
        if scale > 0 and all(isfinite(v) and abs(v) < 1e6 for v in field):
            return field
    except (OSError, ValueError, OverflowError):
        # В частности, ENODATA при устаревших данных датчика.
        pass
    return None


def recording():
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET) as client:
            client.settimeout(.5)
            client.connect(LOG)
            client.sendall(b'status')
            return client.recv(32) in (b'on',b'wait',b'imu')
    except OSError:
        return False


def append(samples, folder=DATA):
    blocks = {}
    for stamp,field in samples:
        blocks.setdefault(stamp//HOUR,bytearray()).extend(RECORD.pack(stamp,*field))
    if not blocks:
        return
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    if folder.is_symlink() or folder.stat().st_uid != os.getuid():
        raise OSError('Недоступен каталог компаса')
    if folder.stat().st_mode & 0o077:
        folder.chmod(0o700)
    if shutil.disk_usage(folder).free < 1 << 30:
        raise OSError('Мало места для записи компаса')
    for hour,block in blocks.items():
        fd = os.open(folder/f'{hour}.mag',os.O_APPEND|os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'a+b') as f:
            stat = os.fstat(fd)
            if stat.st_uid != os.getuid() or stat.st_size+len(block) > LIMIT:
                raise OSError('Недоступен файл компаса')
            if stat.st_mode & 0o077:
                os.fchmod(fd,0o600)
            # После сбоя удаляем только незавершённый хвост одного отсчёта.
            size = stat.st_size-stat.st_size%RECORD.size
            if size != stat.st_size:
                f.truncate(size)
            if size:
                f.seek(size-RECORD.size)
                last = RECORD.unpack(f.read(RECORD.size))[0]
                if last >= RECORD.unpack_from(block)[0]:
                    continue
            f.write(block)


def collect(path):
    batch = []
    start = time.monotonic()
    for i in range(12):
        due = start+i*.04
        time.sleep(max(0.,due-time.monotonic()))
        if time.monotonic()-due > .04:
            break
        field = read_field(path)
        if field is not None:
            stamp = time.time_ns()
            if not batch or stamp > batch[-1][0]:
                batch.append((stamp,field))
    return batch


def run():
    while True:
        try:
            path = device()
            if path is None:
                time.sleep(10)
                continue
            if not recording():
                time.sleep(1)
                continue
            while True:
                batch = collect(path)
                # При отключении Log GPS отбрасываем пограничную половину секунды.
                if not batch or not recording():
                    time.sleep(.5)
                    break
                append(batch)
                time.sleep(.04)
        except OSError:
            time.sleep(10)


class Fields:
    def __init__(self, wall, duration, folder=DATA):
        self.start = round(wall*SECOND)
        self.blocks = {}
        last = self.start + round(duration*SECOND)
        for hour in range((self.start-FRESH)//HOUR,last//HOUR+1):
            try:
                path = folder/f'{hour}.mag'
                if not path.is_symlink() and path.is_file() and path.stat().st_size <= LIMIT:
                    self.blocks[hour] = path.read_bytes()
            except OSError:
                continue

    def at(self,t):
        stamp = self.start+round(t*SECOND)
        for hour in range(stamp//HOUR,(stamp-FRESH)//HOUR-1,-1):
            data = self.blocks.get(hour)
            if not data:
                continue
            indices = range(len(data)//RECORD.size)
            i = bisect_right(indices,stamp,key=lambda j: RECORD.unpack_from(data,j*RECORD.size)[0])
            if i:
                when,x,y,z = RECORD.unpack_from(data,(i-1)*RECORD.size)
                if 0 <= stamp-when <= FRESH and all(isfinite(v) for v in (x,y,z)):
                    return x,y,z
        return None


if __name__=='__main__':
    run()
