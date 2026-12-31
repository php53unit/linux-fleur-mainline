"""Элементы управления GTK для сенсорного экрана."""
from bisect import bisect_left, bisect_right
from math import ceil, isfinite, log1p

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gtk, Pango

from scene import BLUE, GOLD, MINT, color, dot, polygon


def style():
    Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
    css = Gtk.CssProvider()
    css.load_from_data(b"""
    .motion { background-color: #111d28; color: #e7f1f6; }
    .motion headerbar, .control { background: #172634; color: #e7f1f6; }
    .motion button, .motion combobox button { min-height: 34px; padding: 3px 9px;
       border-radius: 7px; border: none; color: #d9e7ef; background: #273c4d;
       box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }
    .motion button:hover { background: #354e5e; }
    .motion button:active, .motion button:checked, .motion button.play {
       background: #54e3bf; color: #0c2627; }
    .motion button:disabled { color: #728799; background: #1c3041; }
    .motion button:focus { outline: 2px solid #f6bc75; outline-offset: -2px; }
    .motion .views button { min-width: 25px; padding: 3px 4px; }
    .motion label { font-size: 13px; }
    .motion .muted { font-size: 12px; color: #afc3d1; }
    .motion .time { font-size: 13px; font-feature-settings: "tnum"; }
    .motion .title { font-size: 16px; font-weight: bold; }
    .motion headerbar.trace .title { font-size: 14px; }
    .motion scale { padding: 0 8px; min-height: 38px; }
    .motion scale trough, .motion scale highlight { background: transparent; border: 0; }
    .motion scale slider { background: #eaf7ff; min-width: 6px; min-height: 34px;
        border-radius: 3px; margin: -16px -3px; border: 0; box-shadow: none; }
    .motion spinbutton { min-height: 36px; }
    """)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def label(value='', css='', align=.5):
    widget = Gtk.Label(label=value,xalign=align)
    widget.set_ellipsize(Pango.EllipsizeMode.END)
    if css:
        widget.get_style_context().add_class(css)
    return widget


def button(caption, callback, hint, icon=False):
    widget = Gtk.Button()
    if icon:
        widget.set_image(Gtk.Image.new_from_icon_name(caption, Gtk.IconSize.BUTTON))
    else:
        widget.set_label(caption)
    widget.set_tooltip_text(hint)
    widget.get_accessible().set_name(hint)
    widget.connect('clicked', lambda _: callback())
    return widget


def row(*items, margin=0):
    box = Gtk.Box(spacing=6, margin_start=margin, margin_end=margin)
    for widget, expand in items:
        box.pack_start(widget, expand, True, 0)
    return box


def vertical(spacing=0, border=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, border_width=border)


def clock(t,precise=False):
    if precise:
        seconds,tenths = divmod(round(t*10),10)
        return f'{clock(seconds)},{tenths}'
    h, remainder = divmod(int(t), 3600)
    m, s = divmod(remainder, 60)
    return (f'{h}:' if h else '') + f'{m:02}:{s:02}'


def time_window(duration, span, anchor, fraction):
    """Удерживаем момент между пальцами, пока не достигнут край записи."""
    span = min(duration,max(1.,span))
    return max(0.,min(duration-span,anchor-fraction*span)),span


def timeline_bars(track, left, span, count, series=False):
    # На обзоре дня достаточно готовых максимумов за секунду. При
    # увеличении ищем только отсчёты внутри видимого окна.
    overview = span >= count*2
    peaks = track.seconds if overview else track.peaks
    start = int(left) if overview else bisect_left(track.times,left)
    bars = []
    for i in range(1,count+1):
        t = left+span*i/count
        if i==count or not span:
            end = int(left+span)+1 if overview else bisect_right(track.times,left+span,start)
        else:
            end = int(t) if overview else bisect_left(track.times,t,start)
        if series and overview and i in (1,count):
            # В крайние секундные максимумы могли попасть соседние серии.
            a = bisect_left(track.times,left) if i==1 else bisect_left(track.times,start)
            b = bisect_right(track.times,left+span) if i==count else bisect_left(track.times,end)
            peak = max(track.peaks[a:b],default=-1)
        else:
            peak = max(peaks[start:end],default=-1)
        bars.append(min(34,3+13*log1p(peak)) if peak>=0 else 0)
        start = end
    return bars


class Timeline(Gtk.Box):
    def __init__(self, seek):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,spacing=4)
        self.track = None
        self.on_window = None
        self.mode = 'room'
        self.path_starts = ()
        self.map_ranges = []
        self.bars = []
        self.left,self.span = 0.,1.
        self.press = self.pinch_start = None
        self.first = label('','time',0)
        self.last = label('','time',1)
        self.overview = button('Вся запись',self.reset,'Показать всю запись')
        self.bounds = row((self.first,True),(self.overview,False),(self.last,True),margin=6)
        self.bounds.show_all()
        self.bounds.set_no_show_all(True)
        self.bounds.hide()
        self.add(self.bounds)
        overlay = Gtk.Overlay(height_request=40)
        self.add(overlay)
        self.graph = Gtk.DrawingArea(height_request=40)
        self.graph.connect('draw',self.draw)
        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, .02)
        self.slider.set_draw_value(False)
        self.slider.set_round_digits(-1)
        self.slider.get_accessible().set_name('Время от начала записи в секундах')
        self.slider.connect('value-changed',lambda widget: seek(widget.get_value()))
        self.slider.connect('key-press-event',self.key)
        self.slider.connect('change-value',self.keyboard_seek)
        # Gtk.Scale хранит время всей записи и обрабатывает клавиатуру.
        # Окно графика поверх него принимает все касания, включая первое
        # касание двумя пальцами. Штатный бегунок не знает про масштаб.
        self.slider.set_opacity(0)
        overlay.add(self.slider)
        overlay.add_overlay(self.graph)
        self.pinch = Gtk.GestureZoom.new(self.graph)
        self.pinch.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.pinch.connect('begin',self.begin_pinch)
        self.pinch.connect('scale-changed',self.scale)
        self.pinch.connect('end',self.end_pinch)
        self.pinch.connect('cancel',self.end_pinch)
        self.drag = Gtk.GestureDrag.new(self.graph)
        self.drag.connect('drag-begin',self.begin_drag)
        self.drag.connect('drag-update',self.move)
        self.drag.connect('drag-end',self.release)
        self.drag.connect('cancel',self.cancel)

    def configure(self, track, series=None, t=0.):
        self.track = track
        self.series = series
        self.start,self.end = series or (0.,track.duration if track else 1.)
        self.press = self.pinch_start = None
        self.map_ranges = []
        title,hint = ('Вся серия','Показать всю серию') if series else ('Вся запись','Показать всю запись')
        self.overview.set_label(title)
        self.overview.set_tooltip_text(hint)
        self.overview.get_accessible().set_name(hint)
        # Один диапазон для клавиатуры, касаний и проигрывателя. Время
        # остаётся абсолютным от начала записи, в том числе у одиночного шага.
        self.slider.get_adjustment().configure(t,self.start,self.end,.02,5.,0.)
        self.reset()

    def reset(self):
        self.show_span(self.end-self.start,self.start,0.)

    def show_span(self, span, anchor, fraction):
        duration = self.end-self.start
        offset,self.span = time_window(duration,span,anchor-self.start,fraction)
        self.left = self.start+offset
        self.bars = []
        zoomed = self.span<duration
        self.bounds.set_visible(zoomed)
        if zoomed:
            for widget,t in ((self.first,self.left),(self.last,self.left+self.span)):
                widget.set_text(clock(t,self.span<10))
        self.graph.queue_draw()
        if self.on_window:
            self.on_window()

    def set_time(self,t,playing=False):
        # При ручном просмотре другого места таймер не отбирает шкалу.
        t = max(self.start,min(self.end,t))
        cursor = self.slider.get_value()
        follow = not playing or (not self.press and not self.pinch_start and
                                 self.left<=cursor<=self.left+self.span)
        if follow and self.bounds.get_visible() and not self.left<=t<=self.left+self.span:
            self.show_span(self.span,t,.2 if playing else .5)
        self.slider.set_value(t)

    def keyboard_seek(self,widget,scroll,t):
        self.set_time(t)
        return True

    def key(self,widget,event):
        if event.keyval in (Gdk.KEY_0,Gdk.KEY_KP_0):
            self.reset()
        elif event.keyval in (Gdk.KEY_plus,Gdk.KEY_equal,Gdk.KEY_KP_Add,Gdk.KEY_minus,Gdk.KEY_KP_Subtract):
            factor = 2 if event.keyval in (Gdk.KEY_minus,Gdk.KEY_KP_Subtract) else .5
            self.show_span(self.span*factor,self.left+self.span/2,.5)
        else:
            return False
        return True

    def width(self):
        return max(1,self.graph.get_allocated_width()-16)

    def fraction(self,x):
        return max(0.,min(1.,(x-8)/self.width()))

    def begin_pinch(self,gesture,sequence):
        self.press = None
        ok,x,_ = gesture.get_bounding_box_center()
        if self.track and ok:
            self.pinch_start = self.span,self.left+self.fraction(x)*self.span
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def scale(self,gesture,factor):
        ok,x,_ = gesture.get_bounding_box_center()
        if self.pinch_start and ok and isfinite(factor) and factor>0:
            span,anchor = self.pinch_start
            self.show_span(span/factor,anchor,self.fraction(x))

    def end_pinch(self,*_):
        self.pinch_start = None

    def begin_drag(self,gesture,x,y):
        if self.pinch_start or not self.track or not self.span:
            return
        self.slider.grab_focus()
        t = self.slider.get_value()
        position = (t-self.left)/self.span
        handle = 0<=position<=1 and abs(8+position*self.width()-x)<=16
        self.press = x,self.left,t if handle else None
        self.moved = False

    def move(self,gesture,dx,dy):
        if not self.press or (not self.moved and abs(dx)<5):
            return
        self.moved = True
        x,left,t = self.press
        delta = dx/self.width()*self.span
        if t is not None:
            self.slider.set_value(max(left,min(left+self.span,t+delta)))
        elif self.bounds.get_visible():
            self.show_span(self.span,left-delta,0.)
        else:
            self.slider.set_value(left+self.fraction(x+dx)*self.span)

    def release(self,gesture,dx,dy):
        if self.press and not self.moved and abs(dx)<5 and abs(dy)<8:
            self.slider.set_value(self.left+self.fraction(self.press[0]+dx)*self.span)
        self.press = None

    def cancel(self,*_):
        self.press = None

    def highlight(self,spans):
        if self.map_ranges!=spans:
            self.map_ranges = spans
            self.graph.queue_draw()

    def draw(self, widget, cr):
        if self.track is None:
            return
        width = self.width()
        count = max(1,width//3)
        tr = self.track
        left,right = self.left,self.left+self.span
        scale = width/self.span if self.span else 0.
        if len(self.bars) != count:
            self.bars = timeline_bars(tr,left,self.span,count,self.series is not None)
        progress = (self.slider.get_value()-left)/self.span if self.span else 0.
        if self.mode=='map' and self.map_ranges:
            # Совпадает с рабочей областью бегунка. Даже единичный замер
            # на многочасовой шкале получает различимую метку.
            for start,end in self.map_ranges:
                if start>right:
                    break
                if end<left:
                    continue
                x = max(0,min(width-3,int((start-left)*scale)))
                length = min(width-x,max(3,ceil((end-left)*scale)-x))
                cr.rectangle(8+x,0,length,40)
            color(cr,BLUE,.24)
            cr.fill_preserve()
            cr.save()
            cr.clip()
            color(cr,BLUE)
            cr.rectangle(8,36,width,4)
            cr.fill()
            cr.restore()
        for i, height in enumerate(self.bars):
            color(cr, MINT if i/count <= progress else '#617f94')
            cr.rectangle(8+i*width/count,20-height/2,2,height)
            cr.fill()
        steps = self.mode in ('walk','trace','continuous')
        marks = self.path_starts if steps else tr.jump_times
        if self.mode=='walk':
            marks = tr.walk.starts
        color(cr,MINT if steps else GOLD)
        for t in marks[bisect_left(marks,left):bisect_right(marks,right)]:
            x = 8+(t-left)*scale
            if steps:
                cr.rectangle(x-1,2,3,6)
            else:
                cr.move_to(x-4,1)
                cr.line_to(x+4,1)
                cr.line_to(x,8)
                cr.close_path()
        cr.fill()
        if 0<=progress<=1:
            x = 8+progress*width
            color(cr,'#eaf7ff')
            cr.rectangle(x-3,4,6,30)
            cr.fill()
            for y in (4,34):
                dot(cr,(x,y),3,'#eaf7ff')
        else:
            x,d = (1,6) if progress<0 else (width+15,-6)
            polygon(cr,[(x,20),(x+d,14),(x+d,26)],'#eaf7ff')
        if self.slider.has_visible_focus():
            Gtk.render_focus(self.slider.get_style_context(),cr,0,0,width+16,40)


class Preferences(Gtk.ScrolledWindow):
    def __init__(self, room, save, clear_cache):
        super().__init__()
        self.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_height(160)
        panel = vertical(9,14)
        self.add(panel)
        self.fields = []
        for i,(caption,value) in enumerate(zip(
                ('Ширина, м','Глубина, м','Высота, м','Старт X, м','Старт Y, м','Старт Z, м','Масса, г','Длина шага, см'),
                (*room.dimensions,*room.origin,room.mass,room.stride*100))):
            if i in (0,3,6):
                panel.add(label({0:'Комната',3:'Начало отсчёта',6:'Телефон'}[i], 'title',0))
            low, high, step = (1,2000,1) if i==6 else (1 if i<3 else 0, 50,.1)
            if i==7:
                low, high, step = 30,130,1
            spin = Gtk.SpinButton.new_with_range(low,high,step)
            spin.set_numeric(True)
            spin.set_value(value)
            spin.set_width_chars(5)
            spin.get_accessible().set_name(caption)
            self.fields.append(spin)
            panel.add(row((label(caption,align=0),True),(spin,False)))
        for i in range(3):
            def limit(spin, target=self.fields[i+3]):
                target.set_range(0,spin.get_value())
            self.fields[i].connect('value-changed',limit)
            limit(self.fields[i])
        self.compass = label('','muted',0)
        panel.add(self.compass)
        self.online = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.online.get_accessible().set_name('Подложка OpenStreetMap')
        panel.add(row((label('OpenStreetMap', 'title',0),True),(self.online,False)))
        self.clear = button('Очистить кэш расчётов', clear_cache, 'Удалить кадры и сводки, сохранив исходные записи')
        panel.add(self.clear)
        info = Gtk.Label(xalign=0, label='При включении сервер OpenStreetMap получает запросы на видимый район карты. Логи остаются на телефоне.\n\n'
                         'Маршрут по шагам приблизительный. Верх телефона должен смотреть вперёд. Без компаса направление отсчитывается от первого шага участка.\n\n'
                         'Когда магнитометр доступен, служба «Движения» записывает поле вместе с Log GPS. Очистка кэша сохраняет записи датчиков.\n\n'
                         'Включите «Путь → Непрерывно» для совместного расчёта по датчикам, шагам и GPS. Оранжевая линия означает низкую точность, голубая — поправку GPS.\n\n'
                         'В «Шагах» кнопка «3D» переключает объёмный вид и вид сверху. Высота модели над шагами задаётся параметром «Старт Z». На непрерывном пути точки отмечают шаги.\n\n'
                         'При признаках подмены программа исключает GPS из расчёта пути. Остаются датчики телефона и шаги. GPS возвращается после 30 секунд согласованных данных.\n\n'
                         'На карте оранжевая линия показывает оценку по шагам и компасу от последней проверенной точки. «Пропуск» означает, что часть движения неизвестна. Кнопка «Исходный GPS» показывает все записанные координаты.\n\n'
                         'Сдвигайте карту одним пальцем, меняйте масштаб двумя. Голубые полосы внизу шкалы отмечают время прохождения видимых участков маршрута.\n\n'
                         'Разведите два пальца на шкале времени, чтобы рассмотреть участок записи. Сдвигайте шкалу одним пальцем. Для перемотки коснитесь шкалы или потяните белый бегунок. «Вся запись» вернёт обзор.\n\n'
                         'На карте остаётся маршрут за время между подписями на шкале. Нажмите «Вписать», чтобы увидеть этот участок целиком.\n\n'
                         'На увеличенной шкале «Шаги» в 3D и оба режима «Пути» показывают только выбранный интервал. Отдельные сетки идут по времени слева направо. У каждой свой отсчёт координат.\n\n'
                         'Коснитесь сетки, чтобы раскрыть всю серию на полный экран. Шкала и воспроизведение останутся в границах серии. «Назад» вернёт прежний обзор.\n\n'
                         'В обычном режиме положение оценивается между остановками до 4 с. После пропуска отсчёт начинается заново.\n\n'
                         'Телефон на схеме увеличен. Оранжевая стрелка суммы сил увеличена в 6 раз. Длинные стрелки ограничены.')
        info.set_line_wrap(True)
        info.set_max_width_chars(42)
        info.get_style_context().add_class('muted')
        panel.add(info)
        panel.add(button('Готово',save,'Применить параметры'))

    def apply(self, room):
        for field in self.fields:
            field.update()
        values = [s.get_value() for s in self.fields]
        room.dimensions, room.origin, room.mass = tuple(values[:3]), tuple(values[3:6]), values[6]
        room.stride = values[7]/100
