#!/usr/bin/python3
"""Движение — нативный просмотр архивов Log GPS для Phosh."""
from bisect import bisect_right
import math
from pathlib import Path
import sys
import threading
import time

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk

import scene
import storage
import motion_cache
import magnetometer
import fusion
from domain import forces
from geomap import Map
from widgets import Preferences, Timeline, button, clock, label, row, style, vertical


class Stage(Gtk.DrawingArea):
    def __init__(self, room):
        super().__init__(height_request=112)
        self.room = room
        self.camera = scene.Camera()
        self.track = self.map = None
        self.interval = None
        self.t = 0.
        self.mode = 'room'
        self.path = None
        self.path_message = ''
        self.walk_zoom = 1.
        self.walk_3d = True
        self.pan = (0.,0.)
        self.message = 'Выберите запись'
        self.connect('draw',self.paint)
        self.drag = Gtk.GestureDrag.new(self)
        self.drag.connect('drag-begin', self.begin)
        self.drag.connect('drag-update', self.move)
        self.drag.connect('drag-end', self.release)
        self.drag.connect('cancel', self.cancel)
        self.panels = []
        self.tap = self.on_series = None
        self.pinch_start = self.start = None
        self.pinch = Gtk.GestureZoom.new(self)
        self.pinch.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.pinch.connect('begin',self.begin_pinch)
        self.pinch.connect('scale-changed',self.scale_map)
        self.pinch.connect('end',self.end_pinch)
        self.pinch.connect('cancel',self.end_pinch)
        self.get_accessible().set_name('3D-комната. Для вращения проведите пальцем')
        self.set_can_focus(True)
        self.connect('key-press-event',self.key)

    def pinch_center(self,gesture):
        ok,x,y = gesture.get_bounding_box_center()
        if not ok:
            return 0.,0.
        return x-self.get_allocated_width()/2,y-self.get_allocated_height()/2

    def begin_pinch(self,gesture,sequence):
        self.tap = None
        view = self.map
        if self.mode!='map' or not view or view.zoom is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        # Сохраняем точку под серединой пальцев один раз на весь жест.
        self.pinch_start = view,view.zoom,view.world_at(*self.pinch_center(gesture))
        self.start = None
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def scale_map(self,gesture,factor):
        if self.pinch_start is None:
            return
        view,zoom,anchor = self.pinch_start
        if self.mode=='map' and view is self.map:
            view.pinch(zoom,anchor,factor,*self.pinch_center(gesture))
            self.queue_draw()

    def end_pinch(self,*_):
        self.pinch_start = None

    def begin(self, gesture=None, x=0, y=0):
        if self.pinch_start:
            return
        self.tap = None
        if gesture and self.on_series:
            for i,panel in enumerate(self.panels):
                if panel.contains(x,y):
                    self.tap = time.monotonic(),i,panel
                    break
        if self.mode == 'walk' and not self.walk_3d:
            self.start = self.pan
        elif self.mode == 'map':
            self.start = (self.map.x,self.map.y) if self.map and self.map.zoom is not None else None
        else:
            self.start = self.camera.yaw,self.camera.pitch

    def move(self, gesture, dx, dy):
        if self.start is None or self.pinch_start:
            return
        if self.tap:
            if math.hypot(dx,dy)<7:
                return
            self.tap = None
        x,y = self.start
        if self.mode == 'walk' and not self.walk_3d:
            self.pan = x+dx,y+dy
        elif self.mode == 'map':
            if not self.map or self.map.zoom is None:
                return
            scale = 256*2**self.map.zoom
            self.map.x = x-dx/scale
            self.map.y = max(0.,min(1.,y-dy/scale))
        else:
            self.camera.yaw = x-dx*.01
            self.camera.pitch = max(.12,min(1.42,y+dy*.01))
        self.queue_draw()

    def cancel(self,*_):
        self.tap = self.start = None

    def release(self,gesture,dx,dy):
        tap = self.tap
        self.cancel()
        if tap and self.on_series and math.hypot(dx,dy)<7:
            since,i,panel = tap
            if time.monotonic()-since<.6 and i<len(self.panels) and self.panels[i]==panel:
                self.on_series(i,panel.interval)

    def key(self, _, event):
        if event.keyval in (Gdk.KEY_Return,Gdk.KEY_KP_Enter) and self.on_series and self.panels:
            i = next((i for i,p in enumerate(self.panels) if p.interval[0]<=self.t<=p.interval[1]),0)
            self.on_series(i,self.panels[i].interval)
            return True
        delta = {Gdk.KEY_Left:(-18,0),Gdk.KEY_Right:(18,0),
                 Gdk.KEY_Up:(0,-18),Gdk.KEY_Down:(0,18)}.get(event.keyval)
        if delta:
            self.begin()
            self.move(None,*delta)
            return True
        return False

    def zoom(self, change):
        if self.mode == 'walk' and not self.walk_3d:
            if change:
                self.walk_zoom = max(.5,min(16,self.walk_zoom*1.5**change))
            else:
                self.walk_zoom,self.pan = 1.,(0.,0.)
        elif self.mode == 'map':
            if self.map and self.map.zoom is not None:
                if change:
                    self.map.zoom = max(0,min(self.map.max_zoom(),self.map.zoom+change))
                else:
                    self.map.fit(self.get_allocated_width(),self.get_allocated_height())
        elif change:
            self.camera.zoom = max(1,min(4,self.camera.zoom*1.4**change))
        else:
            self.camera = scene.Camera()
        self.queue_draw()

    def paint(self, _, cr):
        w,h = self.get_allocated_width(), self.get_allocated_height()
        self.panels = []
        if not self.track:
            scene.text(cr,w/2,h/2,self.message,13)
        elif self.mode == 'walk' and self.walk_3d:
            self.panels = scene.steps_3d(cr,w,h,self.camera,self.track,self.t,self.room,self.interval)
        elif self.mode == 'walk':
            scene.route(cr,w,h,self.track,self.t,self.room.stride,self.walk_zoom,self.pan)
        elif self.mode == 'trace':
            self.panels = scene.trajectory(cr,w,h,self.camera,self.track,self.t,self.track.frame(self.t),self.interval)
        elif self.mode == 'continuous':
            self.panels = scene.continuous(cr,w,h,self.camera,self.track,self.t,self.path,self.path_message,self.interval)
        elif self.mode == 'map':
            if self.map is None:
                scene.text(cr,w/2,h/2,self.message,13)
                return
            self.map.draw(cr,w,h,self.t)
            if self.map.online and any(self.map.images.get(k,True) is None for k in self.map.visible):
                scene.text(cr,w/2,25,'Часть карты недоступна',12,scene.GOLD)
        else:
            scene.draw(cr,w,h,self.room,self.camera,self.track,self.t,self.track.frame(self.t))


class Player(Gtk.Box):
    def __init__(self, display):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,spacing=5,border_width=10)
        self.get_style_context().add_class('control')
        self.display = display
        self.timeline = Timeline(self.seek)
        self.play = button('media-playback-start-symbolic',self.toggle,'Воспроизвести',True)
        self.play.get_style_context().add_class('play')
        self.play.set_size_request(56,44)
        self.speed = Gtk.ComboBoxText()
        self.speed.get_accessible().set_name('Скорость воспроизведения')
        self.rates = [.25,.5,1,2,4,8,16,32,64,128]
        for rate in self.rates:
            self.speed.append_text(f'{rate:g}×')
        self.speed.set_active(2)
        self.stamp = label('—','time',0)
        self.elapsed = label('00:00 / 00:00','time',1)
        scale = vertical(5)
        scale.add(row((self.stamp,True),(self.elapsed,True)))
        scale.add(self.timeline)
        self.pack_start(scale,True,True,0)
        controls = row((button('−5 с',lambda:self.skip(-5),'Назад на 5 секунд'),True),
                       (self.play,True),(button('+5 с',lambda:self.skip(5),'Вперёд на 5 секунд'),True),
                       (self.speed,False))
        controls.set_valign(Gtk.Align.CENTER)
        self.add(controls)
        self.timer = None
        self.t = 0.
        self.set_sensitive(False)

    def configure(self, track, series=None, t=0.):
        self.stop()
        self.set_sensitive(track is not None)
        self.t = t
        self.timeline.configure(track,series,t)
        self.play.set_sensitive(self.timeline.end>self.timeline.start)
        if track:
            self.seek(self.timeline.slider.get_value())
        else:
            self.stamp.set_text('—')
            self.elapsed.set_text('00:00 / 00:00')

    def skip(self, delta):
        self.timeline.set_time(self.t+delta)

    def seek(self, t):
        tr = self.timeline.track
        if not tr:
            return
        self.t = min(tr.duration,t)
        self.last = time.monotonic()
        self.stamp.set_text(time.strftime('%H:%M:%S',time.localtime(tr.wall+self.t)))
        start,end = self.timeline.start,self.timeline.end
        precise = self.timeline.series is not None and end-start<60
        self.elapsed.set_text(f'{clock(self.t-start,precise)} / {clock(end-start,precise)}')
        self.timeline.graph.queue_draw()
        self.display(self.t)

    def toggle(self):
        if self.timer:
            self.stop()
        elif self.timeline.track and self.timeline.end>self.timeline.start:
            self.timeline.set_time(self.timeline.start if self.t>=self.timeline.end else self.t)
            self.last = time.monotonic()
            self.timer = GLib.timeout_add(33,self.tick)
            self.icon('pause','Пауза')

    def icon(self, name, hint):
        self.play.set_image(Gtk.Image.new_from_icon_name('media-playback-'+name+'-symbolic',Gtk.IconSize.BUTTON))
        self.play.set_tooltip_text(hint)
        self.play.get_accessible().set_name(hint)

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
            self.icon('start','Воспроизвести')

    def tick(self):
        delta = (time.monotonic()-self.last)*self.rates[self.speed.get_active()]
        self.timeline.set_time(self.t+delta,playing=True)
        if self.t >= self.timeline.end:
            self.timer = None
            self.icon('start','Воспроизвести')
            return False
        return True


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, initial=None):
        super().__init__(application=app,title='Движение',default_width=360,default_height=648)
        self.get_style_context().add_class('motion')
        self.room = scene.Room()
        self.generation = 0
        self.pending_path = None
        self.map_state = None
        self.header = Gtk.HeaderBar(title='Движение',show_close_button=True)
        self.settings = button('preferences-system-symbolic',self.preferences,'Настройки',True)
        self.header.set_decoration_layout(':close')
        self.header.pack_start(self.settings)
        self.set_titlebar(self.header)
        self.stack = Gtk.Stack(homogeneous=False)
        self.add(self.stack)
        self.prefs = Preferences(self.room, self.preferences, self.clear_cache)
        # Минимальный размер портретного содержимого не должен мешать повороту.
        body = Gtk.ScrolledWindow(min_content_width=268, min_content_height=170)
        self.stack.add_named(body,'main')
        self.stack.add_named(self.prefs,'settings')
        self.files = Gtk.ComboBoxText()
        self.files.get_accessible().set_name('День или отдельная запись')
        self.files.connect('changed',self.open)
        refresh = button('view-refresh-symbolic',self.refresh,'Обновить архивы',True)
        self.top = row((self.files,True),(refresh,False),margin=10)
        self.top.set_margin_top(8)
        self.stage = Stage(self.room)
        self.stage.on_series = self.open_series
        self.overview = None
        self.player = Player(self.display)
        self.player.timeline.on_window = self.time_window
        self.stage.connect_after('draw',self.map_intervals)
        self.space = Gtk.Box()
        body.add(self.space)
        self.view = vertical()
        self.view.add(self.top)
        self.space.pack_start(self.view,True,True,0)
        self.side = vertical()
        self.space.pack_end(self.side,False,True,0)
        self.modes = modes = []
        for key,caption in (('room','3D'),('map','Карта'),('walk','Шаги'),('trace','Путь')):
            mode = Gtk.RadioButton.new_with_label_from_widget(modes[0] if modes else None,caption)
            mode.set_mode(False)
            modes.append(mode)
            mode.connect('toggled', self.switch,key)
        modes[3].set_tooltip_text('Траектория телефона в 3D')
        modes[3].get_accessible().set_name('Траектория телефона в 3D')
        self.back = button('‹ Назад',self.close_series,'Вернуться к обзору серий')
        self.series_title = label('','time')
        toolbar = row((self.back,False),(self.series_title,True),*[(mode,True) for mode in modes],
                      (button('zoom-out-symbolic',lambda:self.stage.zoom(-1),'Отдалить',True),False),
                      (button('zoom-in-symbolic',lambda:self.stage.zoom(1),'Приблизить',True),False),
                      (button('zoom-fit-best-symbolic',lambda:self.stage.zoom(0),'Вписать',True),False),margin=10)
        toolbar.set_spacing(3)
        toolbar.set_margin_top(8)
        toolbar.get_style_context().add_class('views')
        self.view.add(toolbar)
        self.view.pack_start(self.stage,True,True,0)
        self.warning = label('','muted')
        self.side.add(self.warning)
        self.info = label('','time')
        self.note = label('','muted')
        self.side.add(self.info)
        self.side.add(self.note)
        self.details = Gtk.Stack()
        self.legend = [label('—','time') for _ in range(3)]
        for item in self.legend:
            item.set_justify(Gtk.Justification.CENTER)
        legend = row(*[(item,True) for item in self.legend])
        legend.set_homogeneous(True)
        legend.set_size_request(-1,50)
        self.details.add_named(legend,'room')
        self.first = button('Старт',self.first_fix,'Перейти к первой точке маршрута')
        self.jump = button('Скачки',self.next_jump,'Следующий подозрительный скачок GPS')
        self.to_steps = button('К шагам',self.next_steps,'Показать следующий путь по шагам и компасу')
        self.raw = Gtk.ToggleButton(label='Исходный GPS')
        self.raw.set_tooltip_text('Показать исходные координаты, включая подозрительные')
        self.raw.connect('toggled',lambda _:self.switch(self.modes[1],'map'))
        self.details.add_named(row((self.first,True),(self.to_steps,True),(self.jump,True),
                                   (self.raw,True),margin=10),'map')
        self.previous_leg = button('‹ Назад',lambda:self.go_leg(-1),'Предыдущий участок ходьбы')
        self.next_leg = button('Далее ›',lambda:self.go_leg(1),'Следующий участок ходьбы')
        self.spatial = Gtk.ToggleButton(label='3D')
        self.spatial.set_active(True)
        self.spatial.set_tooltip_text('Переключить объёмный маршрут и вид сверху')
        self.spatial.get_accessible().set_name('Показывать шаги в 3D')
        self.spatial.connect('toggled',lambda _:self.switch(self.modes[2],'walk'))
        self.details.add_named(row((self.previous_leg,True),(self.spatial,True),
                                   (self.next_leg,True),margin=12),'walk')
        self.previous_move = button('go-previous-symbolic',lambda:self.go_leg(-1),'Предыдущий участок движения',True)
        self.next_move = button('go-next-symbolic',lambda:self.go_leg(1),'Следующий участок движения',True)
        self.continuous = Gtk.ToggleButton(label='Непрерывно')
        self.continuous.set_active(True)
        self.continuous.set_tooltip_text('Объединить датчики, шаги и GPS')
        self.continuous.get_accessible().set_name('Непрерывная 3D-траектория')
        self.continuous.connect('toggled',lambda _:self.switch(self.modes[3],'trace'))
        self.details.add_named(row((self.previous_move,True),(self.continuous,True),
                                   (self.next_move,True),margin=12),'trace')
        self.side.add(self.details)
        self.side.add(self.player)
        self.connect('destroy',self.close_view)
        body.connect('size-allocate',self.layout)
        self.wide = None
        self.connect('key-press-event',self.shortcut)
        self.show_all()
        self.back.hide()
        self.series_title.hide()
        self.warning.hide()
        self.jump.hide()
        self.refresh(initial)

    def series_layout(self,active):
        self.stage.panels = []
        self.stage.on_series = None if active else self.open_series
        for widget in (self.top,*self.modes,self.info,self.note,self.details,self.settings):
            widget.set_visible(not active)
        self.back.set_visible(active)
        self.series_title.set_visible(active)
        body = self.stack.get_child_by_name('main')
        self.layout(body,body.get_allocation())
        self.stage.grab_focus()
        self.stage.queue_draw()

    def open_series(self,index,interval):
        bar,stage = self.player.timeline,self.stage
        t = self.player.t
        fullscreen = self.get_window().get_state() & Gdk.WindowState.FULLSCREEN
        camera = stage.camera
        self.overview = camera,bar.left,bar.span,t,fullscreen
        total = len(stage.panels)
        title = 'Шаги в 3D' if stage.mode=='walk' else 'Путь в 3D'
        self.series_title.set_text(f'Серия {index+1}/{total}' if total>1 else title)
        stage.camera = scene.Camera()
        stage.camera.yaw,stage.camera.pitch = camera.yaw,camera.pitch
        self.series_layout(True)
        self.player.configure(stage.track,interval,t if interval[0]<=t<=interval[1] else interval[0])
        if not fullscreen:
            self.fullscreen()

    def close_series(self):
        if self.overview is None:
            return
        self.stage.camera,left,span,t,fullscreen = self.overview
        self.overview = None
        self.series_layout(False)
        self.player.configure(self.stage.track,t=t)
        # Возвращаем окно отдельно от бегунка. Он мог оставаться за краем.
        self.player.timeline.show_span(span,left,0.)
        if not fullscreen:
            self.unfullscreen()

    def shortcut(self, _, event):
        if self.overview and event.keyval == Gdk.KEY_Escape:
            self.close_series()
            return True
        if event.keyval == Gdk.KEY_Escape and self.stack.get_visible_child_name() == 'settings':
            self.preferences()
            return True
        if event.state & Gdk.ModifierType.CONTROL_MASK:
            if self.overview and event.keyval!=Gdk.KEY_space:
                return False
            if event.keyval == Gdk.KEY_comma:
                self.preferences()
                return True
            if self.stack.get_visible_child_name() == 'main':
                if Gdk.KEY_1 <= event.keyval <= Gdk.KEY_5:
                    if event.keyval >= Gdk.KEY_4:
                        self.continuous.set_active(event.keyval==Gdk.KEY_5)
                    self.modes[min(event.keyval-Gdk.KEY_1,3)].set_active(True)
                    return True
                if event.keyval == Gdk.KEY_space:
                    self.player.toggle()
                    return True
        return False

    def layout(self, _, size):
        landscape = size.width >= 602 and size.height < 460
        compact = landscape and self.overview is not None
        self.player.set_orientation(Gtk.Orientation.HORIZONTAL if compact else Gtk.Orientation.VERTICAL)
        self.player.set_border_width(5 if compact else 10)
        wide = landscape and not compact
        if wide == self.wide:
            return
        self.wide = wide
        self.space.set_orientation(Gtk.Orientation.HORIZONTAL if wide else Gtk.Orientation.VERTICAL)
        self.side.set_size_request(296 if wide else -1,-1)
        self.side.set_valign(Gtk.Align.CENTER if wide else Gtk.Align.FILL)

    def close_view(self, *_):
        self.generation += 1
        self.player.stop()
        if self.stage.map:
            self.stage.map.online = False

    def refresh(self, initial=None):
        self.saved_day = None
        self.files.remove_all()
        self.reset('Поиск записей…')
        token = self.generation
        def scan():
            try:
                options = storage.catalog()
            except OSError:
                options = []
            if initial:
                options.insert(0,(initial,'Выбранный архив'))
            GLib.idle_add(self.listed,token,options)
        threading.Thread(target=scan,daemon=True).start()

    def listed(self, token, options):
        if token != self.generation:
            return
        self.sources = [src for src,_ in options]
        for _,title in options:
            self.files.append_text(title)
        if options:
            self.files.set_active(0)
        else:
            self.reset('Записей пока нет')
            self.note.set_text('Включите Log GPS и обновите список')

    def reset(self, message):
        self.close_series()
        self.close_view()
        self.stage.panels = []
        self.stage.message = message
        self.stage.track = self.stage.map = None
        self.pending_path = self.stage.path = None
        self.raw_map = self.step_map = self.pending_map = None
        self.to_steps.hide()
        self.player.timeline.path_starts = ()
        self.player.configure(None)
        self.warning.hide()
        self.info.set_text('')
        self.note.set_text('')
        self.first.set_sensitive(False)
        self.next_leg.set_sensitive(False)
        self.previous_leg.set_sensitive(False)
        self.previous_move.set_sensitive(False)
        self.next_move.set_sensitive(False)
        self.jump.hide()
        self.prefs.clear.set_sensitive(True)
        for item in self.legend:
            item.set_text('—')
        self.stage.queue_draw()

    def open(self, combo):
        index = combo.get_active()
        if index < 0:
            return
        source = self.sources[index]
        daily = isinstance(source,storage.Day)
        self.reset('Чтение дня…' if daily else 'Чтение записи…')
        token = self.generation
        # До обновления списка можно вернуться из файла в день без повторного расчёта.
        if daily and self.saved_day is not None:
            if self.saved_day[0] == source:
                self.loaded(token,self.saved_day[1])
                return
            self.saved_day = None
        self.prefs.clear.set_sensitive(False)
        self.prefs.clear.set_label('Очистить кэш расчётов')
        def progress(seconds):
            if token == self.generation:
                self.stage.message = 'Прочитано  '+clock(seconds)
                self.stage.queue_draw()
        def worker():
            try:
                tr = storage.load(source, lambda: token != self.generation,
                                  lambda s:GLib.idle_add(progress,s),cached=True)
            except (ValueError, OSError, RuntimeError, KeyError):
                GLib.idle_add(self.loaded,token,None)
            else:
                GLib.idle_add(self.loaded,token,tr)
        threading.Thread(target=worker,daemon=True).start()

    def loaded(self, token, tr):
        if token != self.generation:
            return
        if not tr:
            self.reset('Не удалось прочитать архив')
            self.note.set_text('Проверьте файл и доступ к Log GPS')
            return
        self.prefs.clear.set_sensitive(True)
        source = self.sources[self.files.get_active()]
        if isinstance(source,storage.Day) and not tr.warning:
            self.saved_day = source,tr
        self.map_state = None
        self.stage.track = tr
        self.next_leg.set_sensitive(bool(tr.walk.starts))
        self.previous_leg.set_sensitive(bool(tr.walk.starts))
        self.prepare_path()
        self.current_leg = None
        self.stage.walk_zoom,self.stage.pan = 1.,(0.,0.)
        self.jump.set_tooltip_text(f'Перейти к скачку GPS. Всего скачков: {len(tr.jumps)}')
        self.warning.set_text(tr.warning)
        self.warning.set_visible(bool(tr.warning))
        self.player.configure(tr)

    def time_window(self):
        # Прокрутка шкалы не меняет время проигрывателя и не вызывает display.
        stage,bar = self.stage,self.player.timeline
        stage.interval = (bar.left,bar.left+bar.span) if bar.bounds.get_visible() else bar.series
        if stage.mode=='map' and stage.map:
            stage.map.set_window(stage.interval)
        if stage.mode in ('map','trace','continuous') or (stage.mode=='walk' and stage.walk_3d):
            stage.queue_draw()

    def map_intervals(self,stage,cr):
        # После первой отрисовки известны масштаб и фактический размер
        # карты, в том числе после поворота экрана и кнопки «Вписать».
        if stage.mode=='map':
            spans = stage.map.visible_times(stage.get_allocated_width(),stage.get_allocated_height()) if stage.map else []
            self.player.timeline.highlight(spans)

    def first_fix(self):
        self.player.timeline.set_time(max(0.,self.stage.map.times[0]))
        self.stage.zoom(0)

    def next_steps(self):
        self.player.stop()
        view = self.stage.map
        legs = list(view.walks)
        leg = next((leg for leg in legs if max(leg.start,leg.times[0])>self.player.t),legs[0])
        self.player.timeline.set_time(max(leg.start,leg.times[0]))
        view.fit(self.stage.get_allocated_width(),self.stage.get_allocated_height(),leg)
        self.stage.queue_draw()

    def prepare_map(self,tr):
        stride = self.room.stride
        if self.stage.map:
            self.stage.map.online = False
        if self.step_map and self.step_map.path.stride!=stride:
            self.step_map = None
        if self.raw.get_active() and not self.raw_map:
            self.raw_map = Map(tr,self.stage.queue_draw)
        view = self.raw_map if self.raw.get_active() else self.step_map
        self.stage.map = view
        self.map_state = None
        self.jump.set_visible(bool(view and view.jumps))
        self.to_steps.set_visible(bool(view and view.walks))
        self.first.set_sensitive(bool(view and view.times))
        if view:
            view.online = self.prefs.online.get_active()
            self.time_window()
            if view.zoom is not None:
                view.zoom = min(view.zoom,view.max_zoom())
            return
        token = self.generation,stride
        if self.pending_map==token:
            return
        self.pending_map = token
        self.stage.message = 'Проверка GPS и расчёт шагов…'
        source = self.sources[self.files.get_active()]
        saved = self.saved_day
        def cancelled():
            return self.pending_map!=token or self.generation!=token[0]
        def worker():
            try:
                def previous():
                    return storage.previous_fix(source,tr.wall,stride,cancelled,saved)
                path = fusion.MapPath(tr,stride,magnetometer.load_profile(),previous,cancelled)
                result = None if cancelled() else Map(tr,self.stage.queue_draw,path)
            except (ArithmeticError,IndexError,ValueError,OSError):
                result = None
            GLib.idle_add(ready,result)
        def ready(result):
            if cancelled():
                return
            self.pending_map = None
            self.step_map = result
            if self.stage.mode=='map' and not self.raw.get_active():
                if result:
                    self.prepare_map(tr)
                else:
                    self.stage.message = 'Ошибка расчёта маршрута'
                self.display(self.player.t)
                self.stage.queue_draw()
        threading.Thread(target=worker,daemon=True).start()

    def next_jump(self):
        self.player.stop()
        times = self.stage.track.jump_times
        t = times[bisect_right(times,self.player.t) % len(times)]
        self.player.timeline.set_time(t)
        self.stage.zoom(0)

    def go_leg(self, delta):
        self.player.stop()
        tr = self.stage.track
        starts = tr.walk.starts if self.stage.mode=='walk' else self.player.timeline.path_starts
        if not starts:
            return
        index = bisect_right(starts,self.player.t)-1
        target = (index+delta)%len(starts) if index >= 0 or delta > 0 else -1
        self.player.timeline.set_time(starts[target])
        if self.stage.mode == 'walk':
            self.stage.zoom(0)

    def prepare_path(self):
        tr = self.stage.track
        if not tr:
            return
        if self.stage.mode=='map':
            self.prepare_map(tr)
        starts = tr.move_times
        if self.stage.mode == 'continuous':
            stride = self.room.stride
            if self.stage.path and self.stage.path.stride != stride:
                self.stage.path = None
            starts = self.stage.path.starts if self.stage.path else ()
            token = self.generation,stride
            if not self.stage.path and self.pending_path != token:
                self.pending_path = token
                self.stage.path_message = 'Объединение данных…'
                def worker():
                    try:
                        path = fusion.Continuous(stride,magnetometer.load_profile())
                        result = path.build(tr,lambda:self.pending_path!=token)
                    except (ArithmeticError,IndexError,ValueError):
                        result = None
                    GLib.idle_add(self.path_ready,token,result)
                threading.Thread(target=worker,daemon=True).start()
        self.player.timeline.path_starts = starts
        self.previous_move.set_sensitive(bool(starts))
        self.next_move.set_sensitive(bool(starts))
        self.player.timeline.graph.queue_draw()

    def path_ready(self,token,result):
        if token!=self.pending_path:
            return
        self.pending_path = None
        self.stage.path = result
        if result is None:
            self.stage.path_message = 'Ошибка расчёта траектории'
        else:
            self.prepare_path()
        if self.stage.mode=='continuous':
            self.display(self.player.t)

    def clear_cache(self):
        self.saved_day = None
        try:
            motion_cache.clear()
            self.prefs.clear.set_label('Кэш расчётов очищен')
        except OSError:
            self.prefs.clear.set_label('Ошибка очистки · повторить')

    def preferences(self):
        if self.stack.get_visible_child_name()=='main':
            self.player.stop()
            self.header.get_style_context().remove_class('trace')
            sensor = magnetometer.device()
            field = magnetometer.read_field(sensor) if sensor else None
            status = 'нет свежих данных' if sensor else 'недоступен'
            if field:
                status = f'{math.hypot(*field):.1f} мкТл сейчас'
                profile = magnetometer.load_profile()
                if not fusion.checked_field(field,profile):
                    status = 'поле отклонено'
                elif profile and not 15 <= math.hypot(*field) <= 80:
                    status = 'поправка для курса'
            self.prefs.compass.set_text('Магнитометр · '+status)
            self.stack.set_visible_child_name('settings')
            self.header.set_title('Настройки')
            icon, hint = 'go-previous-symbolic','Применить и вернуться'
        else:
            self.prefs.apply(self.room)
            self.stack.set_visible_child_name('main')
            self.view_title()
            if self.stage.track:
                self.map_state = None
                self.prepare_path()
                self.display(self.player.t)
            icon, hint = 'preferences-system-symbolic','Настройки'
        self.settings.set_image(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.BUTTON))
        self.settings.set_tooltip_text(hint)
        self.settings.get_accessible().set_name(hint)

    def view_title(self):
        if self.stage.mode=='walk' and self.stage.walk_3d:
            self.header.get_style_context().add_class('trace')
            self.header.set_title('Шаги в 3D')
        elif self.stage.mode in ('trace','continuous'):
            self.header.get_style_context().add_class('trace')
            self.header.set_title('Непрерывный путь' if self.stage.mode=='continuous' else 'Траектория телефона')
        else:
            self.header.get_style_context().remove_class('trace')
            self.header.set_title('Движение')

    def switch(self, toggle, mode):
        if not toggle.get_active():
            return
        self.close_series()
        self.stage.panels = []
        self.stage.walk_3d = self.spatial.get_active()
        self.stage.mode = 'continuous' if mode=='trace' and self.continuous.get_active() else mode
        self.view_title()
        self.details.set_visible_child_name(mode)
        self.player.timeline.mode = self.stage.mode
        self.prepare_path()
        self.player.timeline.graph.queue_draw()
        self.stage.get_accessible().set_name({'room':'Вращаемая 3D-комната','map':'Карта маршрута. Масштаб меняется двумя пальцами или кнопками',
                                             'walk':'Шаги в 3D. Коснитесь серии или нажмите Enter для увеличения' if self.stage.walk_3d else 'Маршрут по шагам сверху',
                                             'trace':'Траектория телефона. Коснитесь серии или нажмите Enter для увеличения'}[mode])
        if self.stage.track:
            self.display(self.player.t)
        self.stage.queue_draw()

    def show_step_map(self,view,t):
        path = view.path
        leg = path.at(t)
        count = leg.count(t) if leg else 0
        times = self.stage.track.walk.times
        total = bisect_right(times,t)-bisect_right(times,leg.anchor) if leg else 0
        state = (bisect_right(view.times,t),leg,count,total,path.blocked(t),bool(leg and t>=leg.gap))
        if self.map_state==state:
            return
        self.map_state = state
        self.stage.queue_draw()
        point = view.position(t)
        if leg:
            stamp = time.strftime('%H:%M:%S',time.localtime(self.stage.track.wall+leg.anchor))
            if count:
                steps = f'{count} из {total}' if count<total else str(count)
                self.info.set_text(f'Шаги + компас · {steps} · ≈ {count*path.stride:.1f} м')
            elif total:
                self.info.set_text('Нет надёжного курса · точка удержана')
            else:
                self.info.set_text('Последняя проверенная точка GPS')
            reason = 'Риск подмены' if path.blocked(t) else 'Нет GPS'
            gap = ' · пропуск' if t>=leg.gap or count<total else ''
            self.note.set_markup(f'<span foreground="{scene.GOLD}">{reason} · опора {stamp}{gap}</span>')
        elif point:
            self.info.set_text(f'{point[0]:.6f}°    {point[1]:.6f}°')
            self.note.set_text('GPS · точка прошла проверку')
        else:
            self.info.set_text('Нет проверенной точки GPS')
            self.note.set_text('Риск подмены · нет опоры' if path.blocked(t) else
                               'До привязки ' + clock(math.ceil(view.times[0]-t)) if view.times else
                               'Для привязки нужен надёжный сигнал')

    def show_continuous(self,t):
        path = self.stage.path
        if not path:
            self.info.set_text('')
            self.note.set_text('Расчёт по датчикам, шагам и GPS')
            return
        _,state = path.at(t)
        if not state:
            self.info.set_text('Положение неизвестно')
            self.note.set_text('Пропуск измерений' if path.sections else 'Нужны акселерометр и гироскоп')
            return
        self.info.set_text('   '.join(f'{a} {v:+z.2f}' for a,v in zip('XYZ',state.point))+' м')
        if path.gps_blocked(t):
            detail = 'нет оценки' if state.flags==fusion.HOLD else f'{state.speed:.2f} м/с'
            self.note.set_markup(f'<span foreground="{scene.GOLD}">Риск подмены · GPS исключён</span>  ·  {detail}')
            return
        number = bisect_right(path.beginnings,t)
        if state.flags == fusion.HOLD:
            status = 'движение неизвестно'
        elif state.flags & fusion.WEAK:
            status = f'{state.speed:.2f} м/с · низкая точность'
        elif state.flags == fusion.REST:
            k = bisect_right(path.starts,t)
            status = 'до движения '+clock(math.ceil(path.starts[k]-t)) if k<len(path.starts) else '0 м/с'
        else:
            status = f'{state.speed:.2f} м/с'
        self.note.set_text(f'Участок {number}/{len(path.sections)}  ·  {status}')

    def show_trace(self,tr,t):
        frame = tr.frame(t)
        if not frame or frame.position is None:
            self.info.set_text('Положение неизвестно')
            self.note.set_text('Нужны акселерометр и гироскоп' if not frame or not frame.gyro
                               else 'Перенос до 4 с между остановками')
            return
        self.info.set_text('   '.join(f'{a} {v:+z.2f}' for a,v in zip('XYZ',frame.position))+' м')
        i = bisect_right(tr.times,t)-1
        trail = tr.trails.get(frame.segment)
        count = bisect_right(tr.move_times,t)
        if not trail or i < trail.indices[0]:
            if count < len(tr.moves):
                self.note.set_text(f'До переноса {clock(math.ceil(tr.move_times[count]-t))} · всего {len(tr.moves)}')
            else:
                self.note.set_text('Нет подтверждённых переносов на участке')
            return
        _,last,correction = tr.moves[count-1]
        _,speed = trail.progress(tr,i)
        if i < last:
            self.note.set_text(f'Перенос {count}/{len(tr.moves)}  ·  {speed:.2f} м/с')
        else:
            status = 'Покой' if tr.flags[i]==3 else 'Без переноса'
            self.note.set_text(f'{status} · 0 м/с · поправка {correction*100:.1f} см')

    def display(self, t):
        previous = self.stage.t
        self.stage.t = t
        tr = self.stage.track
        if self.stage.mode=='continuous':
            self.show_continuous(t)
            self.stage.queue_draw()
            return
        if self.stage.mode == 'trace':
            self.show_trace(tr,t)
            self.stage.queue_draw()
            return
        if self.stage.mode == 'walk':
            walk = tr.walk
            count,leg,n = walk.at(t)
            total = len(walk.times)
            stride = self.room.stride
            self.info.set_text(f'Шаги {count} из {total}  ·  путь ≈ {count*stride:.1f} м')
            if leg is not self.current_leg:
                if not self.stage.walk_3d:
                    self.stage.zoom(0)
                self.current_leg = leg
            if leg:
                index = bisect_right(walk.starts,t)
                detail = 'нет курса' if leg.source=='unknown' else f'смещение ≈ {math.hypot(*leg.points[n])*stride:.1f} м'
                title = 'Итог участка' if walk.ended(t,count) else 'Участок'
                self.note.set_text(f'{title} {index}/{len(walk.legs)}  ·  {detail}')
            elif total:
                self.note.set_text(f'До первого шага {clock(math.ceil(walk.starts[0]-t))}  ·  всего ≈ {total*stride:.1f} м')
            else:
                self.note.set_text('Длина шага в настройках · '+str(round(stride*100))+' см')
            self.stage.queue_draw()
            return
        if self.stage.mode == 'map':
            view = self.stage.map
            if not view:
                self.info.set_text('')
                self.note.set_text('Исходный GPS доступен отдельно')
                return
            # Бегунок может пересечь границу окна между двумя замерами GPS.
            if view.in_window(t)!=view.in_window(previous):
                self.stage.queue_draw()
            if view.path:
                self.show_step_map(view,t)
                return
            point = tr.fix(t)
            state = (bisect_right(tr.gps_times,t),point is not None)
            if state != self.map_state:
                self.map_state = state
                self.stage.queue_draw()
            if point:
                self.info.set_text(f'{point[0]:.6f}°    {point[1]:.6f}°')
            elif tr.first_fix is not None and t<tr.first_fix:
                self.info.set_text('Первый сигнал через '+clock(math.ceil(tr.first_fix-t)))
            else:
                self.info.set_text('Нет координат в этот момент')
            j = bisect_right(tr.jump_times,t)-1
            if j >= 0 and t-tr.jump_times[j] < 2.5:
                length = tr.jumps[tr.jump_times[j]]
                delta = f'{length/1000:.1f} км' if length >= 1000 else f'{length:.0f} м'
                self.note.set_markup(f'<span foreground="{scene.GOLD}">Скачок GPS · {delta}</span>')
            elif tr.first_fix is None:
                self.info.set_text('Доступны данные датчиков' if tr.times else 'Нет данных о движении')
                self.note.set_text('')
            else:
                self.note.set_text('Исходные точки GPS без проверки')
            return
        self.stage.queue_draw()
        frame = tr.frame(t)
        if frame:
            loc = self.room.location(frame)
            if loc:
                self.info.set_text('   '.join(f'{axis} {v:.2f}' for axis,v in zip('XYZ',loc))+' м')
                if self.room.inside(loc):
                    self.note.set_text(f'Оценка от старта · участок {frame.segment} · {self.room.mass:g} г')
                else:
                    self.note.set_text('Вне комнаты · модель показана на старте')
            else:
                self.info.set_text('Положение неизвестно')
                self.note.set_text('Показан только наклон' if not frame.gyro else 'Ориентация в точке старта')
        else:
            self.info.set_text('Нет измерений')
            self.note.set_text('')
        vectors = forces(frame.specific,self.room.mass) if frame else (None,)*3
        for name, color, widget, v in zip(('Тяжесть','Опора','Сумма'),(scene.BLUE,scene.MINT,scene.GOLD),self.legend,vectors):
            value = f'{math.hypot(*v):.3f} Н' if v is not None else '—'
            widget.set_markup(f'<span foreground="{color}">{name}</span>\n<b>{value}</b>')


def main():
    style()
    GLib.set_application_name('Движение')
    initial = Path(sys.argv[1]).resolve() if len(sys.argv)==2 else None
    app = Gtk.Application(application_id='org.fleur.Motion', flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect('activate',lambda app: Window(app,initial).present())
    return app.run([sys.argv[0]])


if __name__ == '__main__':
    sys.exit(main())
