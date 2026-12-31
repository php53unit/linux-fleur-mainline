"""Общая шкала времени для карты, графика и 3D."""
from array import array
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from math import dist, hypot, nan

from domain import G, GPS_TIMEOUT, MAX_GAP, ZERO, add, attitude, corrected_motion, distance, rotate
from walking import detect_steps

REST_TIME = .3
MAX_MOVE = 4.
MIN_MOVE = .01


@dataclass(frozen=True)
class Frame:
    rotation: tuple
    specific: tuple
    position: tuple | None
    gyro: bool
    segment: int


class Trail:
    """Только кадры переносов. Длительные остановки не удлиняют линию."""
    def __init__(self):
        self.indices = array('I')
        self.lengths = array('d')
        self.stops = []

    def append(self, track, first, last):
        length = self.lengths[-1] if self.lengths else 0.
        previous = track.position(first)
        for i in range(first,last+1):
            point = track.position(i)
            length += dist(previous,point)
            self.indices.append(i)
            self.lengths.append(length)
            previous = point
        self.stops.append(last)

    def progress(self, track, i):
        index = bisect_right(self.indices,i)-1
        if index < 0:
            return 0.,0.
        speed = 0.
        # Внутри переноса скорость оценивается по соседним точкам уже
        # исправленной траектории. На границах и между переносами она нулевая.
        if (index and index+1 < len(self.indices) and self.indices[index-1] == i-1
                and self.indices[index+1] == i+1):
            speed = dist(track.position(i-1),track.position(i+1))/(track.times[i+1]-track.times[i-1])
        return self.lengths[index],speed


class Track:
    def __init__(self, daily=False):
        self.limit = 5_500_000 if daily else 400_000
        # Час при 50 Гц — около 180 тысяч кадров. Не храним объекты на каждый отсчёт.
        self.times = array('d')
        self.values = array('f')
        self.positions = array('f')
        self.segments = array('I')
        self.flags = bytearray()
        self.peaks = array('f')
        self.start = self.wall = None
        self.duration = 0.
        self.rotation = None
        self.events = []
        self.rmc = {}
        self.moves = []
        self.trails = {}
        self.move_times = []
        self.warning = ''

    def append(self, utc, boot, acc=None, gyro=None, gps=False, point=None, rmc=None):
        if self.start is None:
            self.start, self.wall = boot, utc/1e9
        t = (boot-self.start)/1e9
        if not -10 <= t <= 90000 or len(self.times) + len(self.events) >= self.limit:
            raise ValueError('Некорректная длина записи')
        self.duration = max(self.duration, t)
        if gps:
            t = max(0., t)
            self.events.append((t, point))
            if rmc is not None:
                self.rmc[t] = rmc
            return
        dt = t-self.times[-1] if self.times else 0.
        if dt < 0:
            raise ValueError('Нарушен порядок измерений')
        self.times.append(t)
        q = attitude(self.rotation, dt, acc, gyro) if acc is not None else None
        self.rotation = q
        if q is None:
            self.values.extend((0.,)*7)
            self.flags.append(0)
            self.peaks.append(0.)
            return
        a = rotate(q, acc)
        self.values.extend(q + a)
        residual = hypot(a[0], a[1], a[2]-G)
        self.peaks.append(residual)
        still = gyro is not None and hypot(*gyro) < .045 and residual < .26
        self.flags.append(3 if still else 2 if gyro is not None else 1)

    def finish(self, cancelled=lambda: False, summary=None):
        if not self.times and not self.events:
            raise ValueError('В архиве нет отсчётов')
        self.events.sort(key=lambda p: p[0])
        self.gps_times = [t for t, _ in self.events]
        self.first_fix = next((t for t, p in self.events if p is not None), None)
        if summary is not None:
            self.jumps, self.seconds, self.positions, self.segments, self.steps, self.moves = summary
            self.jump_times = list(self.jumps)
            return self._index_moves(cancelled)
        self.steps = detect_steps(self.times,self.values,self.flags,cancelled)
        if self.steps is None:
            return None
        # -1 обозначает секунду без замеров, 0 — измеренный покой.
        self.seconds = array('f')
        start = 0
        for second in range(int(self.duration)+1):
            end = bisect_left(self.times,second+1,start)
            self.seconds.append(max(self.peaks[start:end],default=-1))
            start = end
        self.jumps = {}
        last = None
        for t, point in self.events:
            if point is None:
                continue
            if last is not None and point != last[1]:
                dt = t-last[0]
                length = distance(last[1],point)
                # Это предупреждение для наземного маршрута. Точки остаются в записи.
                if length > 100 + 90*dt:
                    self.jumps[t] = length
            last = t, point
        self.jump_times = list(self.jumps)
        self.positions = array('f', [nan]) * (3*len(self.times))
        self.segments = array('I', [0]) * len(self.times)
        self.moves = []
        anchor = rest = None
        segment = 0
        offset = ZERO
        for i, flag in enumerate(self.flags):
            if i % 16384 == 0 and cancelled():
                return None
            if flag < 2 or (i and not 0 < self.times[i]-self.times[i-1] <= MAX_GAP):
                rest = anchor = None
            if flag != 3:
                rest = None
                continue
            if rest is None:
                rest = i
            if self.times[i]-self.times[rest] < REST_TIME:
                continue
            if anchor is None or self.times[rest]-self.times[anchor] > MAX_MOVE:
                segment += 1
                offset = ZERO
            elif anchor < rest:
                offset = self._move(anchor,rest,i,segment,offset)
            for j in range(max(rest, (anchor+1) if anchor is not None else 0), i+1):
                self._set(j, segment, offset)
            anchor = i
        return self._index_moves(cancelled)

    def _move(self, first, last, confirmed, segment, offset):
        samples = [(self.times[j], (self.values[7*j+4],self.values[7*j+5],
                                    self.values[7*j+6]-G)) for j in range(first,last+1)]
        # Средние по соседним неподвижным окнам устойчивее одиночного отсчёта.
        before = bisect_left(self.times,self.times[first]-.2,0,first)
        after = bisect_right(self.times,self.times[last]+.2,last,confirmed+1)
        drift = tuple(sum(self.values[7*last+k:7*after:7])/(after-last)
                      -sum(self.values[7*before+k:7*(first+1):7])/(first+1-before)
                      for k in (4,5,6))
        path,correction = corrected_motion(samples,drift)
        # Учитываем максимальное удаление, чтобы сохранить возврат к старту.
        if any(hypot(*p) >= MIN_MOVE for p in path):
            self.moves.append((first,last,correction))
        else:
            path = [ZERO]*len(path)
        for j,delta in enumerate(path,first+1):
            self._set(j,segment,add(offset,delta))
        return add(offset,path[-1])

    def _index_moves(self, cancelled):
        self.move_times = [self.times[first] for first,_,_ in self.moves]
        self.trails = {}
        for first,last,_ in self.moves:
            if cancelled():
                return None
            segment = self.segments[first]
            if segment not in self.trails:
                self.trails[segment] = Trail()
            self.trails[segment].append(self,first,last)
        return self

    def large_correction(self, move):
        first,last,correction = move
        return correction >= max(MIN_MOVE,dist(self.position(first),self.position(last)))

    def position(self, i):
        return tuple(self.positions[i*3:i*3+3])

    def _set(self, index, segment, pos):
        self.segments[index] = segment
        i = index*3
        self.positions[i], self.positions[i+1], self.positions[i+2] = pos

    def frame(self, t):
        i = bisect_right(self.times, t)-1
        if i < 0 or not self.flags[i] or t-self.times[i] > MAX_GAP:
            return None
        q = tuple(self.values[i*7:i*7+4])
        a = tuple(self.values[i*7+4:i*7+7])
        p = self.position(i)
        return Frame(q, a, p if self.segments[i] else None, self.flags[i] >= 2, self.segments[i])

    def fix(self, t):
        i = bisect_right(self.gps_times, t)-1
        if i >= 0 and t-self.gps_times[i] <= GPS_TIMEOUT:
            return self.events[i][1]
        return None
