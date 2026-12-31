#!/usr/bin/python3
"""Нативное окно с локальными вымышленными сообщениями для GTK Broadway."""
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile

from fleur_pdu import Part
from fleur_sms import init, save, status
from fleur_sms_window import Compose, GLib, Gtk, Handy, Window
from unittest.mock import patch


def run():
    Handy.init()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"model.db"
        app = Gtk.Application(application_id="org.fleur.TestSms")
        app.register()
        window = Window(app, path)
        assert window.note.get_visible()
        db = sqlite3.connect(path)
        init(db)
        window.refresh()
        assert window.empty.get_visible()
        stamp = int(datetime(2026, 12, 24, 15, 32).timestamp())
        with db:
            status(db, 1, "full")
            save(db, 1, Part("Библиотека", stamp, "Книга ждёт вас до пятницы.", "2:", 1, 1))
            save(db, 2, Part("Доставка", stamp + 60, "Заказ уже в пункте выдачи. "
                             "Забрать его можно сегодня до 20:00.", "2:", 1, 1))
            save(db, 1, Part("Тест", stamp + 120, "<b>" + "Я"*90 + "</b>", "2:", 1, 1))
        window.refresh()
        assert window.note.get_visible() and not window.empty.get_visible()
        assert len(window.list.get_children()) == 3
        for width in (320, 360, 768, 1024, 1440):
            window.resize(width, 540)
            loop = GLib.MainLoop()
            GLib.timeout_add(120, loop.quit)
            loop.run()
            # У окна Broadway allocation включает внешнюю тень CSD.
            assert window.get_size().width == width
            assert window.get_preferred_width().minimum_width <= 320, window.get_preferred_width()
            for row in window.list:
                assert row.get_allocated_width() <= min(540,width)
                assert row.get_allocated_height() > 52
        dialog = Compose(window)
        dialog.number.set_text("+12345")
        dialog.slot.set_active(1)
        dialog.body.get_buffer().set_text("Привет из модели")
        assert dialog.send_button.get_sensitive()
        with patch("fleur_sms_window.outgoing.request", return_value={"state":"sent","sent":1,"total":1}) as send:
            dialog.response(Gtk.ResponseType.APPLY)
            loop = GLib.MainLoop()
            GLib.timeout_add(200, loop.quit)
            loop.run()
            send.assert_called_once_with(2, "+12345", "Привет из модели")
            assert not dialog.send_button.get_sensitive()
            assert "Передано" in dialog.note.get_text()
        dialog.destroy()
        print("GTK SMS: error, empty, full, long text, 5 widths OK", flush=True)
        if "--preview" in sys.argv:
            window.resize(320, 560)
            with db:
                db.execute("DELETE FROM parts WHERE batch=3")
                status(db, 1, "ready")
            window.refresh()
            window.connect("destroy", Gtk.main_quit)
            GLib.timeout_add_seconds(180, Gtk.main_quit)
            Gtk.main()
        else:
            window.destroy()
        db.close()


if __name__ == "__main__":
    run()
