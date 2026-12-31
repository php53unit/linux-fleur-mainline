#!/usr/bin/python3 -EsB
"""Локальный просмотр входящих без доступа к AT и без уведомлений на экране блокировки."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import threading
import re

import fleur_sms_send as outgoing

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Handy", "1")
from gi.repository import GLib, Gtk, Handy, Pango

DATABASE = Path("/var/lib/fleur-sms/inbox.db")
NOTICES = {
    "error": "приём временно недоступен",
    "full": "память заполнена, новые SMS могут не поступать",
    "unsupported": "одно из сообщений не удалось показать",
    "off": "радио выключено",
    "search": "ожидание регистрации в сети",
}


def label(text, style=None):
    widget = Gtk.Label(label=text, xalign=0)
    widget.set_line_wrap(True)
    widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    widget.set_max_width_chars(32)
    if style:
        widget.get_style_context().add_class(style)
    return widget


def message(slot, sender, stamp, body):
    row = Gtk.ListBoxRow(activatable=False, selectable=False)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=14)
    row.add(box)
    meta = Gtk.Box(spacing=12)
    meta.pack_start(label(sender, "heading"), True, True, 0)
    meta.pack_end(Gtk.Label(label=f"SIM {slot}"), False, False, 0)
    box.pack_start(meta, False, False, 0)
    # Входящие данные не интерпретируются как разметка или ссылки.
    box.pack_start(label(body), False, False, 0)
    when = datetime.fromtimestamp(stamp).astimezone()
    box.pack_start(label(when.strftime("%d.%m.%Y  %H:%M"), "dim-label"), False, False, 0)
    return row


def read(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        notes = [f"SIM {n} — {NOTICES[state]}" for n, state in
                 db.execute("SELECT slot,state FROM status ORDER BY slot") if state in NOTICES]
        messages = db.execute("SELECT slot,sender,stamp,body FROM inbox ORDER BY batch DESC").fetchall()
    return "\n".join(notes), messages


class Compose(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(title="Новое SMS", transient_for=parent, modal=True)
        self.set_default_size(340, 420)
        self.set_destroy_with_parent(True)
        self.sending = False
        self.add_button("Закрыть", Gtk.ResponseType.CLOSE)
        self.send_button = self.add_button("Отправить", Gtk.ResponseType.APPLY)
        box = self.get_content_area()
        box.set_spacing(12)
        box.set_border_width(16)
        self.number = Gtk.Entry(placeholder_text="+7…", input_purpose=Gtk.InputPurpose.PHONE)
        self.number.set_activates_default(False)
        box.pack_start(label("Номер получателя"), False, False, 0)
        box.pack_start(self.number, False, False, 0)
        self.slot = Gtk.ComboBoxText()
        for slot in (1, 2):
            self.slot.append_text(f"SIM {slot}")
        self.slot.set_active(-1)
        box.pack_start(label("Отправить с"), False, False, 0)
        box.pack_start(self.slot, False, False, 0)
        self.body = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        scroll = Gtk.ScrolledWindow()
        scroll.set_min_content_height(90)
        scroll.add(self.body)
        box.pack_start(label("Сообщение"), False, False, 0)
        box.pack_start(scroll, True, True, 0)
        self.note = label("")
        box.pack_start(self.note, False, False, 0)
        self.slot.connect("changed", self.changed)
        self.number.connect("changed", self.changed)
        self.body.get_buffer().connect("changed", self.changed)
        self.response_handler = self.connect("response", self.respond)
        self.connect("delete-event", lambda *_: self.sending)
        self.show_all()
        self.changed()

    def text(self):
        buf = self.body.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)

    def changed(self, *args):
        from fleur_submit_pdu import encode
        try:
            parts = encode(self.number.get_text().strip(), self.text(), reference=0)
            valid = self.slot.get_active() in (0, 1)
            info = f"Частей SMS: {len(parts)}" if valid else "Выберите SIM для отправки."
        except (ValueError, UnicodeError):
            valid = False
            info = "Введите номер и текст сообщения."
        self.send_button.set_sensitive(valid and not self.sending)
        if not self.sending:
            self.note.set_text(info)

    def respond(self, dialog, response):
        if self.sending:
            return
        if response != Gtk.ResponseType.APPLY:
            self.destroy()
            return
        if not self.send_button.get_sensitive():
            return
        slot = self.slot.get_active() + 1
        number, body = self.number.get_text().strip(), self.text()
        self.sending = True
        self.send_button.set_sensitive(False)
        self.number.set_sensitive(False)
        self.slot.set_sensitive(False)
        self.body.set_sensitive(False)
        self.set_response_sensitive(Gtk.ResponseType.CLOSE, False)
        self.note.set_text("Отправка…")

        def work():
            try:
                result = outgoing.request(slot, number, body)
            except Exception:
                result = {"state": "unknown", "sent": 0, "total": 0}
            GLib.idle_add(self.finished, result)

        threading.Thread(target=work, daemon=True).start()

    def finished(self, result):
        self.sending = False
        state = result.get("state")
        count, total = result.get("sent"), result.get("total")
        self.set_response_sensitive(Gtk.ResponseType.CLOSE, True)
        if state == "sent":
            self.note.set_text(f"Передано оператору, частей {count} из {total}.")
        elif state == "failed":
            self.note.set_text(f"Оператор отклонил отправку. Передано {count} из {total}.")
        elif state == "unavailable":
            self.note.set_text("SIM или служба недоступна. Для другой SIM выключите мобильные данные.")
        else:
            self.note.set_text(f"Результат неизвестен. Подтверждено частей {count} из {total}. "
                               "Проверьте получателя перед повтором.")
        # После попытки закрываем форму отправки, чтобы исключить случайный дубль.
        self.number.set_sensitive(False)
        self.slot.set_sensitive(False)
        self.body.set_sensitive(False)
        self.send_button.set_sensitive(False)
        return False


class Window(Handy.ApplicationWindow):
    def __init__(self, app, path=DATABASE):
        super().__init__(application=app, title="SMS")
        self.set_default_size(360, 560)
        self.path = path
        self.content = None
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        header = Handy.HeaderBar(title="SMS", show_close_button=True)
        compose = Gtk.Button(tooltip_text="Написать SMS")
        compose.set_image(Gtk.Image.new_from_icon_name("document-edit-symbolic", Gtk.IconSize.BUTTON))
        compose.get_accessible().set_name("Написать SMS")
        compose.connect("clicked", lambda *_: Compose(self))
        header.pack_end(compose)
        panel.pack_start(header, False, False, 0)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        panel.pack_start(scroll, True, True, 0)
        self.add(panel)
        clamp = Handy.Clamp(maximum_size=540, tightening_threshold=360)
        scroll.add(clamp)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=16)
        clamp.add(box)
        self.note = label("")
        box.pack_start(self.note, False, False, 0)
        self.empty = Handy.StatusPage(icon_name="mail-unread-symbolic", title="Нет сообщений",
                                      description="Здесь появятся входящие SMS с обеих SIM-карт.")
        box.pack_start(self.empty, True, True, 0)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.get_style_context().add_class("content")
        box.pack_start(self.list, False, False, 0)
        self.show_all()
        self.refresh()
        timer = GLib.timeout_add_seconds(3, self.refresh)
        self.connect("destroy", lambda *_: GLib.source_remove(timer))

    def refresh(self):
        try:
            note, messages = read(self.path)
        except sqlite3.Error:
            note, messages = "Не удалось открыть входящие. Повторяем попытку…", []
        if self.content == (note, messages):
            return True
        self.content = note, messages
        self.note.set_text(note)
        self.note.set_visible(bool(note))
        self.empty.set_visible(not messages and not note)
        for child in self.list.get_children():
            child.destroy()
        for item in messages:
            self.list.add(message(*item))
        self.list.show_all()
        self.list.set_visible(bool(messages))
        return True


def activate(app):
    window = app.get_active_window() or Window(app)
    window.present()


if __name__ == "__main__":
    Handy.init()
    app = Gtk.Application(application_id="org.fleur.Sms")
    app.connect("activate", activate)
    raise SystemExit(app.run())
