"""Кэш кадров и сводок в ZIP с метаданными JSON и числовыми массивами."""
from array import array
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import tempfile
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED
import zlib

ROOT = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'fleur-motion'/'tracks'
VERSION = 2
BUDGET = 512*1024**2
ERRORS = (OSError, BadZipFile, ValueError, KeyError, TypeError, EOFError, zlib.error,
          RuntimeError, OverflowError, IndexError)


def stamp(path):
    stat = path.stat()
    return str(path), stat.st_size, stat.st_mtime_ns


def name(kind, identity):
    ident = hashlib.blake2s(str(identity).encode(),digest_size=16).hexdigest()
    return ROOT / f'{kind}-{ident}.zip'


def clear():
    if ROOT.is_symlink():
        raise OSError('Недопустимый путь к кэшу')
    for pattern in ('frames-*.zip','summary-*.zip'):
        for path in ROOT.glob(pattern):
            path.unlink(missing_ok=True)


def trim():
    files = []
    for path in ROOT.glob('*.zip'):
        if path.name.startswith(('frames-', 'summary-')):
            stat = path.stat()
            files.append((stat.st_mtime_ns, stat.st_size, path))
    used = 0
    for _, size, path in sorted(files,reverse=True):
        used += size
        if used > BUDGET:
            path.unlink(missing_ok=True)


def read(path, key, limit):
    try:
        if ROOT.is_symlink() or not path.is_file():
            return None
        with ZipFile(path) as z:
            if sum(item.file_size for item in z.infolist()) > limit:
                return None
            info = json.loads(z.read('meta'))
            if info['key'] != [VERSION,repr(key)]:
                return None
            result = {item.filename:z.read(item) for item in z.infolist() if item.filename != 'meta'}
            return info['data'],result
    except ERRORS:
        return None


def write(path, key, data, buffers, cancelled):
    try:
        ROOT.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        ROOT.mkdir(mode=0o700, exist_ok=True)
        if ROOT.is_symlink() or ROOT.stat().st_uid != os.getuid():
            return
        if ROOT.stat().st_mode & 0o077:
            ROOT.chmod(0o700)
        # Прерванный пересчёт не должен заменить предыдущий исправный результат.
        with tempfile.NamedTemporaryFile(dir=ROOT,delete_on_close=False) as f:
            with ZipFile(f,'w') as z:
                z.writestr('meta',json.dumps(dict(key=[VERSION,repr(key)],data=data)))
                for field, buf in buffers.items():
                    if cancelled():
                        return
                    z.writestr(field, memoryview(buf).cast('B'),
                               compress_type=ZIP_DEFLATED,compresslevel=1)
            f.close()
            if not cancelled():
                os.replace(f.name,path)
    except ERRORS:
        pass


def frame_key(path, tr, bounds):
    # Поворот в начале файла зависит от предыдущего участка суток.
    return stamp(path), bounds, tr.start, tr.times[-1] if tr.times else None, tr.rotation


def restore_frames(path, tr, key):
    cached = read(path,key,48*1024**2)
    if cached is None:
        return False
    try:
        (start,wall,duration,q,events), b = cached
        n = len(b['flags'])
        if (len(b['times']) != n*8 or len(b['values']) != n*28 or len(b['peaks']) != n*4
                or len(tr.times)+len(tr.events)+n+len(events) > tr.limit):
            return False
        rmc = {t:tuple(meta) for t,_,meta in events if meta is not None}
        if any(len(m)!=2 or any(v is not None and not isfinite(v) for v in m)
               for m in rmc.values()):
            return False
        events = [(t, tuple(p) if p else None) for t,p,_ in events]
        tr.start,tr.wall,tr.duration,tr.rotation = start,wall,duration,tuple(q) if q else None
        tr.times.frombytes(b['times'])
        tr.values.frombytes(b['values'])
        tr.peaks.frombytes(b['peaks'])
        tr.flags.extend(b['flags'])
        tr.events.extend(events)
        tr.rmc.update(rmc)
        return True
    except ERRORS:
        return False


def save_frames(path, tr, key, i, j, cancelled):
    events = [(t,p,tr.rmc.get(t)) for t,p in tr.events[j:]]
    write(path,key,[tr.start,tr.wall,tr.duration,tr.rotation,events],
          dict(times=memoryview(tr.times)[i:],values=memoryview(tr.values)[7*i:],
               peaks=memoryview(tr.peaks)[i:],flags=memoryview(tr.flags)[i:]),cancelled)


def summary(path, tr, key):
    cached = read(path,('trajectory',key),16*len(tr.times)+8*1024**2)
    if cached is None:
        return None
    try:
        data, b = cached
        if (len(b['positions']) != 12*len(tr.times) or len(b['segments']) != 4*len(tr.times)
                or len(b['seconds']) != (int(tr.duration)+1)*4):
            return None
        steps = array('I',b['steps'])
        if (steps and steps[-1] >= len(tr.times)) or any(a >= b for a,b in zip(steps,steps[1:])):
            return None
        segments = array('I',b['segments'])
        moves = []
        previous = -1
        for first,last,correction in data['moves']:
            if (not isinstance(first,int) or not isinstance(last,int)
                    or not previous < first < last < len(segments)
                    or not segments[first] or segments[first] != segments[last]
                    or not isfinite(correction) or correction < 0):
                return None
            moves.append((first,last,correction))
            previous = last
        return (dict(data['jumps']),array('f',b['seconds']),array('f',b['positions']),segments,steps,moves)
    except ERRORS:
        return None


def save_summary(path, tr, key, cancelled):
    write(path,('trajectory',key),dict(jumps=list(tr.jumps.items()),moves=tr.moves),
          dict(seconds=tr.seconds,positions=tr.positions,segments=tr.segments,steps=tr.steps),cancelled)
    try:
        trim()
    except OSError:
        pass
