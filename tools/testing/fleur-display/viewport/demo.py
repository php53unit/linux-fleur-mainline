#!/usr/bin/python3
"""Окно для ручной проверки краёв в отдельном сеансе Phoc."""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

width, height = map(int, os.environ.get("SAMPLE", "480x753").split("x"))
window = Gtk.Window(title="Проверка сдвига")
if os.environ.get("MODAL"):
    parent = Gtk.Window(title="Родительское окно")
    parent.set_size_request(240, 300)
    parent.show_all()
    window.set_transient_for(parent)
    window.set_modal(True)
    window.set_resizable(False)
window.set_decorated(False)
window.set_size_request(width, height)
grid = Gtk.Grid()
window.add(grid)
center = Gtk.Label(label=f"Окно  •  {width} × {height}")
center.set_hexpand(True)
center.set_vexpand(True)
grid.attach(center, 1, 1, 1, 1)
for label, x, y in (("Левая", 0, 1), ("Правая", 2, 1), ("Верх", 1, 0), ("Низ", 1, 2)):
    button = Gtk.Button(label=label)
    button.connect("clicked", lambda b: print(b.get_label(), flush=True))
    grid.attach(button, x, y, 1, 1)
window.connect("delete-event", Gtk.main_quit)
window.show_all()
Gtk.main()
