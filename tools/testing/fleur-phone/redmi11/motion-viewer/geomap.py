"""Карта в проекции Web Mercator, маршрут без соединения пропусков GPS."""
from bisect import bisect_left, bisect_right
from http.client import HTTPException
from math import asinh, atan, ceil, cos, degrees, floor, isfinite, log2, pi, radians, sinh, tan
from operator import itemgetter
from pathlib import Path
from urllib.request import Request, urlopen
import io
import threading
import time

import cairo
from gi.repository import GLib

from domain import GPS_TIMEOUT
from walking import STEP_GAP
from scene import BG, GOLD, INK, MINT, MUTED, color, dot, line, polygon, text

TILES = Path(GLib.get_user_cache_dir()) / 'fleur-motion'
WORLD = 40075016.69
SCALE_HEIGHT = 26
TILE_ZOOM = 19
STAMP = itemgetter(0)


def project(lat, lon):
    phi = radians(max(-85.05112878, min(lat, 85.05112878)))
    return (lon+180)/360, (1-asinh(tan(phi))/pi)/2


def time_slice(points,window):
    """Обрезаем линию до прореживания, в том числе между двумя замерами."""
    start,end = window
    if not points or points[0][0]>end or points[-1][0]<start:
        return []
    first = bisect_left(points,start,key=STAMP)
    last = bisect_right(points,end,key=STAMP)
    result = points[first:last]
    for i,t,at in ((last,end,len(result)),(first,start,0)):
        if 0<i<len(points):
            a,b = points[i-1],points[i]
            # Флаг разрыва принадлежит точке после пропуска или скачка.
            if not b[3] and a[0]<t<b[0]:
                f = (t-a[0])/(b[0]-a[0])
                result.insert(at,(t,a[1]+f*(b[1]-a[1]),a[2]+f*(b[2]-a[2]),False))
    return result


def crossing(a,b,box):
    """Время входа и выхода отрезка, даже если оба его конца за экраном."""
    lo,hi = 0.,1.
    for axis,(left,right) in enumerate(box,1):
        start = a[axis]
        change = b[axis]-start
        if change==0:
            if not left<=start<=right:
                return None
            continue
        x,y = (left-start)/change,(right-start)/change
        lo,hi = max(lo,min(x,y)),min(hi,max(x,y))
        if lo>hi:
            return None
    dt = b[0]-a[0]
    return a[0]+lo*dt,a[0]+hi*dt


def route_blocks(points):
    # На длинной записи целые отрезки обычно попадают в окно или за его
    # пределы. Делим на блоки без разрывов с общей точкой на границе.
    block = []
    for pt in points:
        if block and (pt[3] or len(block)>=128):
            yield block
            block = [] if pt[3] else block[-1:]
        block.append(pt)
    if block:
        yield block


def tile(key):
    z, x, y = key
    path = TILES / f'{z}-{x}-{y}.png'
    if path.is_file() and time.time()-path.stat().st_mtime < 7*86400:
        return cairo.ImageSurface.create_from_png(str(path))
    request = Request(f'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                      headers={'User-Agent': 'FleurMotion/1.0 (Phosh; org.fleur.Motion)'})
    with urlopen(request, timeout=6) as response:
        data = response.read(1024*1024)
    surface = cairo.ImageSurface.create_from_png(io.BytesIO(data))
    TILES.mkdir(exist_ok=True, parents=True, mode=0o700)
    path.write_bytes(data)
    return surface


class Map:
    def __init__(self, track, redraw, path=None):
        self.redraw = redraw
        self.track = track
        self.path = path
        self.points = []
        self.jumps = []
        self.walks = {}
        last = None
        legs = {leg.anchor:leg for leg in path.legs if leg.times} if path else {}
        for t, fix in path.fixes if path else track.events:
            if fix is None:
                last = None
                continue
            x, y = project(*fix)
            if self.points:
                x += round(self.points[-1][1]-x)
            jump = not path and t in track.jumps
            split = t in path.breaks if path else jump
            self.points.append((t, x, y, split or last is None or t-last > GPS_TIMEOUT))
            if t in legs:
                # Локальные метры масштабируются на широте опоры. На экране
                # север направлен к меньшим Y. Долгота не рвётся на 180°.
                leg = legs[t]
                unit = WORLD*cos(radians(min(85.,abs(fix[0]))))
                walk = [(t,x,y,True)]
                for stamp,(east,north) in zip(leg.times,leg.offsets[1:]):
                    previous = walk[-1][0]
                    gap = previous<0 or stamp-previous>STEP_GAP
                    walk.append((stamp,x+east/unit,y-north/unit,gap))
                self.walks[leg] = walk
            if jump:
                self.jumps.append(self.points[-1])
            last = t
        self.times = [row[0] for row in self.points]
        self.window = None
        self.gps,self.trails,self.pins = self.points,self.walks,self.jumps
        self.zoom = self.route_scale = None
        self.online = False
        self.images = {}
        self.working = False
        self.visible = set()
        self.blocks = None
        self.viewport = None
        self.ranges = []

    def set_window(self,window):
        if self.window==window:
            return
        self.window = window
        self.route_scale = None
        # Навигация и подсветка шкалы продолжают работать со всей записью.
        if window is None:
            self.gps,self.trails,self.pins = self.points,self.walks,self.jumps
            return
        self.gps = time_slice(self.points,window)
        self.trails = {}
        for leg,walk in self.walks.items():
            part = time_slice(walk,window)
            if part:
                self.trails[leg] = part
        start,end = window
        self.pins = self.jumps[bisect_left(self.jumps,start,key=STAMP):
                               bisect_right(self.jumps,end,key=STAMP)]

    def in_window(self,t):
        return self.window is None or self.window[0]<=t<=self.window[1]

    def position(self,t):
        if not self.path:
            return self.track.fix(t)
        i = bisect_right(self.times,t)-1
        if i<0:
            return None
        leg = self.path.at(t)
        if leg in self.walks:
            _,x,y,_ = self.walks[leg][leg.count(t)]
            return degrees(atan(sinh((.5-y)*2*pi))), (x*360)%360-180
        return self.path.fixes[i][1]

    def max_zoom(self):
        # Последний уровень подложки можно увеличить локально.
        return 22

    def world_at(self,dx,dy):
        scale = 256*2**self.zoom
        return self.x+dx/scale,self.y+dy/scale

    def pinch(self,zoom,anchor,factor,dx,dy):
        if not isfinite(factor) or factor<=0:
            return
        self.zoom = max(0.,min(self.max_zoom(),zoom+log2(factor)))
        scale = 256*2**self.zoom
        self.x = anchor[0]-dx/scale
        self.y = max(0.,min(1.,anchor[1]-dy/scale))

    def _time_points(self):
        yield from self.points
        for walk in self.walks.values():
            yield from walk

    def visible_times(self,w,h):
        if self.zoom is None or not self.points:
            return []
        viewport = self.x,self.y,self.zoom,w,h
        if viewport==self.viewport:
            return self.ranges
        if self.blocks is None:
            self.blocks = []
            for block in route_blocks(self._time_points()):
                _,xs,ys,_ = zip(*block)
                self.blocks.append((min(xs),max(xs),min(ys),max(ys),block))
        left,top = self.world_at(-w/2,-h/2)
        right,bottom = self.world_at(w/2,h/2-SCALE_HEIGHT)
        box = (left,right),(top,bottom)
        spans = []
        for x0,x1,y0,y1,block in self.blocks:
            if x1<left or x0>right or y1<top or y0>bottom:
                continue
            if left<=x0 and x1<=right and top<=y0 and y1<=bottom:
                spans.append((block[0][0],block[-1][0]))
                continue
            for a,b in zip(block,block[1:]):
                interval = crossing(a,b,box)
                if interval is not None:
                    spans.append(interval)
        result = []
        for start,end in sorted(spans):
            if end<0:
                continue
            if result and start<=result[-1][1]:
                result[-1] = result[-1][0],max(result[-1][1],end)
            else:
                result.append((max(0.,start),end))
        self.viewport,self.ranges = viewport,result
        return result

    def fit(self, width, height, leg=None):
        if leg in self.trails:
            points = self.trails[leg]
        else:
            points = self.gps.copy()
            for walk in self.trails.values():
                points.extend(walk)
        if not points:
            return
        _,xs,ys,_ = zip(*points)
        left,right,top,bottom = min(xs),max(xs),min(ys),max(ys)
        self.x,self.y = (left+right)/2,(top+bottom)/2
        factor = min(max(60,width-90)/max(1e-10,right-left),
                     max(60,height-100)/max(1e-10,bottom-top))
        limit = self.max_zoom() if self.trails and not self.online else TILE_ZOOM
        self.zoom = max(0,min(limit,floor(log2(factor/256))))

    def route(self, scale):
        # При плавном жесте не пересчитываем прореживание на каждом кадре.
        scale = 2**ceil(log2(scale))
        if self.route_scale != scale:
            self.route_scale = scale
            self.vertices = []
            # Для отрисовки объединяем соседние точки в пределах половины пикселя.
            # Маркер, пропуски и предупреждения используют полный набор измерений.
            for pt in self.gps:
                if self.vertices and not pt[3]:
                    previous = self.vertices[-1]
                    if max(abs(pt[1]-previous[1]),abs(pt[2]-previous[2]))*scale < .5:
                        continue
                self.vertices.append(pt)
        return self.vertices

    def _load(self, key):
        try:
            surface = tile(key)
        except (OSError, ValueError, cairo.Error, HTTPException):
            surface = None
        GLib.idle_add(self._finish, key, surface)

    def _finish(self, key, surface):
        self.working = False
        self.images[key] = surface
        if self.online:
            self.redraw()

    def background(self, cr, w, h, left, top):
        # В запросах и кэше остаются целые уровни OpenStreetMap. Между ними
        # растягиваем изображения в той же проекции, что и сам маршрут.
        level = min(TILE_ZOOM,floor(self.zoom))
        count = 2**level
        size = 256*2**(self.zoom-level)
        self.visible = set()
        for x in range(floor(left/size),ceil((left+w)/size)):
            for y in range(max(0,floor(top/size)),min(count,ceil((top+h)/size))):
                key = level, x % count, y
                self.visible.add(key)
                if key in self.images:
                    if self.images[key]:
                        x0,y0 = round(size*x-left),round(size*y-top)
                        x1,y1 = round(size*(x+1)-left),round(size*(y+1)-top)
                        cr.save()
                        cr.rectangle(x0,y0,x1-x0,y1-y0)
                        cr.clip()
                        cr.translate(x0,y0)
                        cr.scale((x1-x0)/256,(y1-y0)/256)
                        cr.set_source_surface(self.images[key],0,0)
                        cr.get_source().set_extend(cairo.EXTEND_PAD)
                        cr.paint()
                        cr.restore()
                elif not self.working:
                    self.working = True
                    threading.Thread(target=self._load, args=(key,), daemon=True).start()
        if len(self.images) > 64:
            self.images = {k:v for k,v in self.images.items() if k in self.visible}

    def marker(self,t):
        if not self.in_window(t):
            return None
        if not self.path and self.track.fix(t) is None:
            return None
        leg = self.path.at(t) if self.path else None
        points = self.trails.get(leg,self.gps)
        i = bisect_right(points,t,key=STAMP)-1
        if i>=0:
            return points[i],GOLD if leg else '#0876d8'

    def draw(self, cr, w, h, t):
        color(cr, BG)
        cr.paint()
        if not self.points:
            title = 'Нет надёжной точки GPS' if self.path else 'Нет координат GPS'
            text(cr,w/2,h/2-6,title,15,INK,bold=True)
            text(cr,w/2,h/2+18,'Локальный путь — во вкладке «Шаги»',12,MUTED)
            return
        if self.zoom is None:
            self.fit(w,h)
        if self.zoom is None:
            text(cr,w/2,h/2,'В этом интервале нет маршрута',14,INK)
            return
        scale = 256*2**self.zoom
        left, top = self.x*scale-w/2, self.y*scale-h/2
        meters = WORLD*cos(atan(sinh((.5-self.y)*2*pi)))/scale
        step = 1
        while step < meters*45:
            step *= 2
        while step > meters*95:
            step /= 2
        pixels = step/meters
        for p in range(0, int(w/pixels)+2):
            x = p*pixels-left%pixels
            line(cr,[(x,0),(x,h)], '#284252')
        for p in range(0, int(h/pixels)+2):
            y = p*pixels-top%pixels
            line(cr,[(0,y),(w,y)], '#284252')
        if self.online:
            self.background(cr,w,h,left,top)
        def screen(pt):
            return (pt[1]*scale-left, pt[2]*scale-top)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        route = self.route(scale)
        def stroke_path(points,stroke,size,opacity=1,end=None):
            cr.new_path()
            for pt in points:
                if end is not None and pt[0]>end:
                    break
                if pt[3]:
                    cr.move_to(*screen(pt))
                else:
                    cr.line_to(*screen(pt))
            color(cr,stroke,opacity)
            cr.set_line_width(size)
            cr.stroke()
        if route:
            stroke_path(route,'#132739',6)
            stroke_path(route,'#89adca',3)
            stroke_path(route,'#00bc94',3,end=t)
            for pt,fill in ((self.gps[0],MINT),(self.gps[-1],GOLD)):
                dot(cr,screen(pt),5,BG)
                dot(cr,screen(pt),3.5,fill)
        for pt in self.pins:
            x,y = screen(pt)
            polygon(cr, [(x,y-8),(x-8,y+6),(x+8,y+6)],GOLD,BG)
            text(cr,x,y+4,'!',11,BG,bold=True)
        for section,walk in self.trails.items():
            # Отсчёт в обрезанном фрагменте может начинаться с середины шага.
            cut = bisect_right(walk,t,key=STAMP) if t>=section.start else 0
            ahead = walk[max(0,cut-1):]
            cr.set_dash((4,5))
            stroke_path(ahead,BG,5,.85)
            stroke_path(ahead,GOLD,2.5,.8)
            cr.set_dash(())
            if cut:
                passed = walk[:cut]
                stroke_path(passed,BG,6,.9)
                stroke_path(passed,GOLD,3.5)
                if self.path.stride/meters>=9:
                    for pt in passed[1:-1]:
                        dot(cr,screen(pt),3.1,BG)
                        dot(cr,screen(pt),2.1,GOLD)
            if walk[0][0]==section.anchor or len(walk)==1:
                dot(cr,screen(walk[0]),5,BG)
                dot(cr,screen(walk[0]),3,MINT if walk[0][0]==section.anchor else GOLD)
        current = self.marker(t)
        if current:
            pt,marker = current
            center = screen(pt)
            dot(cr,center,15,marker,.28)
            dot(cr,center,8,'#ffffff')
            dot(cr,center,5.5,marker)
        if not self.gps and not self.trails:
            color(cr,BG,.9)
            cr.rectangle(w/2-118,h/2-18,236,30)
            cr.fill()
            text(cr,w/2,h/2+2,'В этом интервале нет маршрута',13,INK)
        dot(cr,(24,27),19,BG,.88)
        text(cr,24,24,'С',11,INK,bold=True)
        polygon(cr,[(24,27),(19,38),(24,35),(29,38)],MINT)
        color(cr,BG,.92)
        cr.rectangle(0,h-SCALE_HEIGHT,w,SCALE_HEIGHT)
        cr.fill()
        line(cr,[(10,h-15),(10,h-9),(10+pixels,h-9),(10+pixels,h-15)],INK,1.4)
        label = f'{step:g} м' if step < 1000 else f'{step/1000:g} км'
        text(cr,10+pixels/2,h-14,label,10)
        if self.online:
            text(cr,w-8,h-8,'© OpenStreetMap contributors',11,INK,1)
        else:
            text(cr,w-10,h-8,'Без подложки',11,MUTED,1)
