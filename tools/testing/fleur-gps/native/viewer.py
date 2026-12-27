#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Нативные окна Phosh для спутникового приёмника и IIO."""
import math
from pathlib import Path
import socket
import sys
import threading
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk, Pango

IIO = Path('/sys/bus/iio/devices')
SCP = Path('/sys/firmware/devicetree/base/scp@10500000/status')
SOCKET = '/run/fleur-gps.sock'


def accelerometer(root=IIO, scp=SCP):
    for dev in sorted(root.glob('iio:device*')):
        for kind in ('input', 'raw'):
            axes = [dev / f'in_accel_{axis}_{kind}' for axis in 'xyz']
            if not all(p.is_file() for p in axes):
                continue
            try:
                samples = [float(p.read_text()) for p in axes]
                if kind == 'raw':
                    for i, axis in enumerate('xyz'):
                        prefix = f'in_accel_{axis}_'
                        scale = next((dev / item for item in (prefix + 'scale', 'in_accel_scale')
                                      if (dev / item).is_file()), None)
                        if scale is None:
                            return 'Нет масштаба IIO', None
                        offset = next((dev / item for item in (prefix + 'offset', 'in_accel_offset')
                                       if (dev / item).is_file()), None)
                        samples[i] = (samples[i] + (float(offset.read_text()) if offset else 0)) * float(scale.read_text())
                if not all(math.isfinite(v) for v in samples):
                    raise ValueError
                return (dev / 'name').read_text().strip(), samples
            except (OSError, ValueError):
                return 'Ошибка чтения IIO', None
    try:
        if scp.read_bytes().rstrip(b'\x00\n') == b'disabled':
            return 'SCP отключён в ядре', None
    except OSError:
        pass
    return 'Нет датчика IIO', None


def gps(command):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as connection:
        connection.settimeout(6)
        connection.connect(SOCKET)
        connection.sendall(command)
        fields = connection.recv(128).decode('ascii').split()
        if not fields:
            raise ValueError
        return fields


def fix_times(fields):
    if len(fields) != 2 or not all(s.isascii() and s.isdigit() and len(s) <= 14 for s in fields):
        return '—', '—'
    elapsed, first = map(int, fields)
    seconds = (elapsed + (500 if first else 0)) // 1000
    minutes, seconds = divmod(seconds, 60)
    duration = f'{minutes} мин {seconds} с' if minutes else f'{seconds} с'
    if not first:
        return duration, '—'
    try:
        return duration, time.strftime('%H:%M:%S', time.localtime(first))
    except (OverflowError, ValueError, OSError):
        return duration, '—'


def label(style=None):
    widget = Gtk.Label(xalign=0)
    widget.set_line_wrap(True)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    widget.set_max_width_chars(26)
    if style:
        widget.get_style_context().add_class(style)
    return widget


class Viewer(Gtk.ApplicationWindow):
    def __init__(self, app, mode):
        super().__init__(application=app)
        self.mode = mode
        self.pending = False
        self.closed = False
        self.on = False
        self.set_default_size(360, 520)
        header = Gtk.HeaderBar(title='GPS' if mode == 'gps' else 'Акселерометр', show_close_button=True)
        self.set_titlebar(header)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.add(scroll)
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9 if mode == 'gps' else 14, border_width=20)
        scroll.get_style_context().add_class('background')
        scroll.add(panel)
        self.icon = Gtk.Image.new_from_icon_name('location-services-disabled-symbolic'
                         if mode == 'gps' else 'rotation-allowed-symbolic', Gtk.IconSize.DIALOG)
        panel.add(self.icon)
        self.title, self.note = label(), label()
        panel.add(self.title)
        panel.add(self.note)
        self.rows = []
        keys = (['Приём', 'Спутники', 'До координат', 'Первый результат', 'Широта', 'Долгота']
                if mode == 'gps' else ['X', 'Y', 'Z'])
        for key in keys:
            panel.add(Gtk.Separator())
            row = Gtk.Box(spacing=6)
            caption = label()
            caption.set_text(key)
            row.pack_start(caption, True, True, 0)
            value = Gtk.Label(label='—', xalign=1)
            caption.set_mnemonic_widget(value)
            row.pack_end(value, False, False, 0)
            self.rows.append(value)
            panel.add(row)
        if mode == 'gps':
            self.toggle = Gtk.Button(label='Проверка…', height_request=48, sensitive=False)
            self.toggle.get_style_context().add_class('suggested-action')
            self.toggle.connect('clicked', lambda *_: self.update(b'off' if self.on else b'on'))
            panel.add(self.toggle)
        self.connect('destroy', self.stop)
        self.timer = GLib.timeout_add(1000 if mode == 'gps' else 400, self.update)
        self.update()

    def stop(self, *_):
        self.closed = True
        GLib.source_remove(self.timer)

    def update(self, command=b'panel'):
        if self.closed or self.pending:
            return not self.closed
        self.pending = True
        if command != b'panel':
            self.toggle.set_sensitive(False)
            self.toggle.set_label('Ожидание…')

        def sample():
            try:
                result = gps(command) if self.mode == 'gps' else accelerometer()
            except (OSError, ValueError):
                result = ['unavailable'] if self.mode == 'gps' else ('Ошибка датчика', None)
            GLib.idle_add(self.render, result)
        threading.Thread(target=sample, daemon=True).start()
        return True

    def render(self, result):
        self.pending = False
        if self.closed:
            return False
        if self.mode == 'gps':
            state = result[0]
            self.on = state == 'on'
            self.toggle.set_sensitive(state not in ('unavailable', 'busy', 'missing'))
            self.toggle.set_label('Выключить GPS' if self.on else 'Включить GPS')
            if self.on or not self.toggle.get_sensitive():
                self.toggle.get_style_context().remove_class('suggested-action')
            else:
                self.toggle.get_style_context().add_class('suggested-action')
            self.icon.set_from_icon_name('location-services-' + ('active' if self.on else 'disabled')
                                         + '-symbolic', Gtk.IconSize.DIALOG)
            notes = {'off': 'Включите GPS здесь или в шторке.',
                     'busy': 'Идёт запуск GPS.',
                     'missing': 'Запустите Waydroid и повторите.',
                     'denied': 'Проверьте точную геолокацию для «GPS для Debian».',
                     'error': 'Нет ответа от моста GPS.',
                     'unavailable': 'Служба GPS недоступна.'}
            heading = 'GPS в Debian выключен' if state == 'off' else 'GPS недоступен'
            values = ['—'] * 6
            note = notes.get(state, 'Проверьте службу GPS.')
            if self.on:
                if '|' in result:
                    sep = result.index('|')
                    values[2:4] = fix_times(result[sep+1:])
                    result = result[:sep]
                values[0] = (result[1] if len(result) > 1 else '0') + ' Б'
                heading = 'GPS в Debian включён'
                note = 'Мост подключён. Ждём сигнал GPS.' if values[0] == '0 Б' else 'Идёт поиск спутников.'
                if values[3] != '—':
                    note = 'Сигнал потерян. Поиск продолжается.'
                if len(result) == 5:
                    note = 'Получены координаты GPS.'
                    values[1] = result[4]
                    values[4:] = [result[2] + '°', result[3] + '°']
        else:
            note, axes = result
            heading = 'Нет измерений' if axes is None else 'Ускорение'
            values = ['—'] * 3 if axes is None else [f'{n:+.3f} м/с²' for n in axes]
        self.title.set_markup('<span size="large" weight="bold">' + heading + '</span>')
        self.note.set_text(note)
        for widget, value in zip(self.rows, values):
            widget.set_text(value)
        return False


def main(mode):
    app = Gtk.Application(application_id='org.fleur.' + ('GPS' if mode == 'gps' else 'Accelerometer'),
                          flags=Gio.ApplicationFlags.FLAGS_NONE)
    def activate(app):
        window = app.get_active_window() or Viewer(app, mode)
        window.show_all()
        window.present()
    app.connect('activate', activate)
    return app.run([sys.argv[0]])


if __name__ == '__main__':
    if sys.argv[1:] not in (['gps'], ['accel']):
        raise SystemExit(2)
    sys.exit(main(sys.argv[1]))
