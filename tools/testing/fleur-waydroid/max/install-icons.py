#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
from gi.repository import Gio
import os
import re
import tempfile

root = Path.home() / ".local/share/applications"
apk = root / "waydroid.ru.oneme.app.desktop"
alias = root / "fleur-max-apk.desktop"
deb = root / "fleur-max-deb.desktop"
folder = "FleurMax"
if os.getuid() != 1000 or not apk.is_file() or apk.is_symlink():
    raise SystemExit("Не найден ярлык MAX в Phosh")
source = apk.read_text()
assert "Exec=waydroid app launch ru.oneme.app\n" in source
icon = Path.home() / ".local/share/waydroid/data/icons/ru.oneme.app.png"
assert icon.is_file()
backup = Path.home() / ".local/state/fleur-max"
backup.mkdir(exist_ok=True, parents=True, mode=0o700)
if not (backup / apk.name).exists():
    (backup / apk.name).write_text(source)

def put(path, data):
    assert not path.is_symlink()
    if path.exists() and path.read_text() == data:
        return
    with tempfile.NamedTemporaryFile("w",dir=root,delete=False) as out:
        out.write(data)
    os.replace(out.name,path)

# Waydroid обновляет Name при каждом запуске Android, сохраняя NoDisplay.
# Отдельный ярлык оставляет штатную команду и доступ к настройкам APK.
head, rest = source.split("\n[",1) if "\n[" in source else (source,"")
head = re.sub(r"(?m)^Name(?:\[[^\]]+\])?=.*$", lambda m: m[0].split("=")[0]+"=max-apk", head)
head = re.sub(r"(?m)^NoDisplay=.*\n?", "", head)
extra = "\n[" + rest if rest else ""
visible = head + extra
assert not alias.exists() or alias.read_text() == visible or (
    "Exec=waydroid app launch ru.oneme.app\n" in alias.read_text()
    and "\nName=max-apk\n" in alias.read_text())
put(alias, visible)
data = f"""[Desktop Entry]
Type=Application
Name=max-web
Icon={icon}
Exec=/usr/local/lib/fleur-max/launch
Terminal=false
X-Purism-FormFactor=Workstation;Mobile;
Categories=Network;InstantMessaging;
"""
# Сохраняем desktop ID и позицию в папке при смене подписи.
assert not deb.exists() or deb.read_text() in (data, data.replace("Name=max-web", "Name=max-deb"))
put(deb,data)
all_folders = Gio.Settings.new("org.gnome.desktop.app-folders")
pair = Gio.Settings.new_with_path("org.gnome.desktop.app-folders.folder",
    f"/org/gnome/desktop/app-folders/folders/{folder}/")
ids = [alias.name, deb.name]
assert pair.get_strv("apps") in ([], [apk.name, deb.name], ids)
put(apk,head.rstrip() + "\nNoDisplay=true\n" + extra)
assert pair.set_string("name", "MAX")
assert pair.set_boolean("translate",False)
assert pair.set_strv("apps",ids)
prev = all_folders.get_strv("folder-children")
if folder not in prev:
    assert all_folders.set_strv("folder-children",prev+[folder])
# Phoc нормализует Wayland app_id chrome-web.max.ru__-Default.
app = Gio.Settings.new_with_path("sm.puri.phoc.application",
    "/sm/puri/phoc/application/chrome-web-max-ru---default/")
assert app.set_boolean("scale-to-fit", True)
Gio.Settings.sync()
print("MAX folder",pair.get_strv("apps"))
