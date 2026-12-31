#!/usr/bin/python3
from pathlib import Path
from gi.repository import Gio, GLib

DATA = Path('/run/udev/data')


def has_keyboard(directory, inputs=Path('/sys/class/input')):
    for event in inputs.glob('event*'):
        try:
            device = directory / ('c' + (event / 'dev').read_text().strip())
            properties = set(device.read_bytes().splitlines())
        except FileNotFoundError:
            continue
        if b'E:ID_INPUT_KEYBOARD=1' in properties and properties.intersection(
                {b'E:ID_BUS=bluetooth', b'E:ID_BUS=usb'}):
            return True
    return False


def set_visible(visible):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync('sm.puri.OSK0', '/sm/puri/OSK0', 'sm.puri.OSK0',
                      'SetVisible', GLib.Variant('(b)', (visible,)), None,
                      Gio.DBusCallFlags.NO_AUTO_START, 1500, None)
    except GLib.Error as error:
        print(f'Squeekboard: {error}', flush=True)
    return GLib.SOURCE_REMOVE


def main():
    settings = Gio.Settings.new('org.gnome.desktop.a11y.applications')
    key = 'screen-keyboard-enabled'
    pending = None
    previous = None
    show_timer = None

    def update():
        nonlocal previous, show_timer
        enabled = not has_keyboard(DATA)
        if enabled == previous:
            return GLib.SOURCE_CONTINUE
        print(f'Screen keyboard enabled: {enabled}', flush=True)
        changed_setting = settings.get_boolean(key) != enabled
        if changed_setting:
            settings.set_boolean(key, enabled)
            Gio.Settings.sync()
        if show_timer is not None:
            GLib.source_remove(show_timer)
            show_timer = None
        if not enabled:
            set_visible(False)
        elif previous is False or changed_setting:
            # Let Squeekboard process the setting before reopening the panel.
            show_timer = GLib.timeout_add(350, show)
        previous = enabled
        return GLib.SOURCE_CONTINUE

    def show():
        nonlocal show_timer
        show_timer = None
        if not has_keyboard(DATA):
            set_visible(True)
        return GLib.SOURCE_REMOVE

    def refresh():
        nonlocal pending
        pending = None
        update()
        return GLib.SOURCE_REMOVE

    def changed(monitor, file, other, event):
        nonlocal pending
        if file.get_basename().startswith('c13:') and pending is None:
            pending = GLib.timeout_add(150, refresh)

    monitor = Gio.File.new_for_path(str(DATA)).monitor_directory(
        Gio.FileMonitorFlags.NONE, None)
    monitor.connect('changed', changed)
    update()
    GLib.timeout_add_seconds(3, update)
    GLib.MainLoop().run()


if __name__ == '__main__':
    main()
