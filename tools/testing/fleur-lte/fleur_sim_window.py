#!/usr/bin/python3 -IB
"""Окно Phosh для штатного интерфейса ModemManager. Прямого доступа к AT нет."""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Handy", "1")
from gi.repository import Gio, GLib, Gtk, Handy

NAME = "org.freedesktop.ModemManager1"
PATH = "/org/freedesktop/ModemManager1/Modem/0"
IFACE = NAME + ".Modem"


class Window(Handy.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="SIM-карты")
        self.set_default_size(360, 520)
        self.busy = False
        self.problem = ""
        self.proxy = None
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        panel.pack_start(Handy.HeaderBar(title="SIM-карты", show_close_button=True), False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        panel.pack_start(scroll, True, True, 0)
        self.add(panel)
        clamp = Handy.Clamp(maximum_size=500, tightening_threshold=360)
        scroll.add(clamp)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=16)
        clamp.add(box)
        title = Gtk.Label(label="Активная SIM", xalign=0)
        title.get_style_context().add_class("heading")
        box.pack_start(title, False, False, 0)
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        rows.get_style_context().add_class("content")
        box.pack_start(rows, False, False, 0)
        self.controls = []
        for slot in (1, 2):
            row = Handy.ActionRow(title=f"SIM {slot}", icon_name="auth-sim-symbolic")
            button = Gtk.Button(label="Выбрать", valign=Gtk.Align.CENTER, height_request=44)
            button.get_accessible().set_name(f"Выбрать SIM {slot}")
            row.add(button)
            row.set_activatable_widget(button)
            button.connect("clicked", self.select, slot)
            rows.add(row)
            self.controls.append((row, button))
        self.status = Gtk.Label(xalign=0, wrap=True, max_width_chars=32)
        box.pack_start(self.status, False, False, 0)
        self.note = Gtk.Label(xalign=0, wrap=True, max_width_chars=32,
                              label="Для интернета настроена только SIM 1. Выбор карты "
                                    "не включает передачу данных.")
        self.note.get_style_context().add_class("dim-label")
        box.pack_start(self.note, False, False, 0)
        self.show_all()
        self.render()
        Gio.DBusProxy.new_for_bus(
            Gio.BusType.SYSTEM, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
            NAME, PATH, IFACE, None, self.ready)

    def ready(self, source, result):
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_finish(result)
            self.proxy.connect("g-properties-changed", self.render)
            self.proxy.connect("notify::g-name-owner", self.render)
        except GLib.Error:
            self.problem = "Служба модема недоступна."
        self.render()

    def prop(self, name, fallback):
        value = self.proxy.get_cached_property(name) if self.proxy else None
        return value.unpack() if value is not None else fallback

    def render(self, *args):
        valid = bool(self.proxy and self.proxy.get_name_owner() and
                     self.prop("Plugin", "") == "fleur-ccci" and
                     len(self.prop("SimSlots", [])) == 2)
        current = self.prop("PrimarySimSlot", 0) if valid else 0
        state = self.prop("State", 0)
        ready = self.prop("Sim", "/") != "/"
        data = bool(self.prop("Bearers", [])) or state >= 9
        available = current in (1, 2) and state in (6, 7, 8) and not data
        for slot, (row, button) in enumerate(self.controls, 1):
            active = current == slot
            if active:
                subtitle = "Радио выключено" if state == 3 else "Карта готова" if ready else "Статус неизвестен"
            else:
                subtitle = "Радио выключено" if current else "Нет сведений"
            row.set_subtitle(subtitle)
            button.get_accessible().set_name(
                f"Выбрана SIM {slot}" if active else f"Выбрать SIM {slot}")
            button.set_label("Выбрана" if active else "Выбрать")
            button.set_sensitive(available and not active and not self.busy)
        if self.busy:
            text = "Переключение радио…"
        elif not current:
            text = "Выбор SIM сейчас недоступен."
        elif data:
            text = "Сначала выключите мобильные данные в шторке."
        elif state == 3:
            text = "Включите сотовую связь в шторке."
        elif not ready:
            text = f"Модем не подтвердил готовность SIM {current}."
        elif state == 8:
            text = f"SIM {current} зарегистрирована в сети."
        else:
            text = f"SIM {current} готова. Ожидание регистрации."
        self.status.set_text(self.problem or text)

    def select(self, button, target):
        if self.busy or not button.get_sensitive():
            return
        self.busy = True
        self.problem = ""
        self.render()
        self.proxy.call("SetPrimarySimSlot", GLib.Variant("(u)", (target,)),
                        Gio.DBusCallFlags.NO_AUTO_START, 90000, None, self.finished, target)

    def finished(self, proxy, result, target):
        self.busy = False
        try:
            proxy.call_finish(result)
            if self.prop("PrimarySimSlot", 0) != target:
                self.problem = "Модем не подтвердил выбор SIM."
        except GLib.Error as exc:
            name = Gio.DBusError.get_remote_error(exc) or ""
            self.problem = ("Требуется активный сеанс Phosh."
                            if name.endswith(("Unauthorized", "AccessDenied"))
                            else "Не удалось подтвердить переключение. Проверьте состояние радио.")
        self.render()


def activate(app):
    window = app.get_active_window() or Window(app)
    window.present()


if __name__ == "__main__":
    Handy.init()
    app = Gtk.Application(application_id="org.fleur.SimSelector")
    app.connect("activate", activate)
    raise SystemExit(app.run())
