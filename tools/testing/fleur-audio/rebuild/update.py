#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Запуск и пересборка локальных правок Phosh и PipeWire на Miel."""

import fcntl
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

from prepare import CACHE, KIT, build, digest, indexes, sysroot

DATA = Path.home() / ".local/share/miel-audio"
FLEUR = Path("/usr/local/lib/fleur-lte/fleur-phosh-session.sh")
SPA = Path("/usr/lib/aarch64-linux-gnu/spa-0.2")
MODULE = Path("alsa/libspa-alsa.so")
STOCK = {"pipewire": SPA / MODULE, "phosh": Path("/usr/libexec/phosh")}
PACKAGES = {"pipewire": "libspa-0.2-modules", "phosh": "phosh"}


def installed(name):
    fmt = "${db:Status-Status} ${Version} ${source:Package} ${source:Version}"
    info = subprocess.check_output(["dpkg-query", "-W", "-f=" + fmt, PACKAGES[name]],
                                   text=True).split()
    if len(info) != 4 or info[0] != "installed" or info[2] != name:
        raise ValueError(f"{name}: пакет не настроен")
    # При binNMU версия двоичного пакета может отличаться от исходной.
    key = [info[1], info[3], digest(STOCK[name]), digest(KIT / (name + ".diff"))]
    if name == "phosh":
        key.append(digest(FLEUR))
    return key


def output(name, key):
    return DATA / name / key[0].replace(":", "_") / ("phosh" if name == "phosh" else MODULE)


def ready(name, key):
    path = output(name, key)
    try:
        if name == "phosh" and not os.access(path, os.X_OK):
            return False
        return path.with_suffix(".ready").read_text().split() == [*key, digest(path)]
    except (OSError, ValueError):
        return False


def wrapper(path):
    # Оставляем настройки плитки и часов, меняем только путь к Phosh.
    script = FLEUR.read_text()
    if script.count(str(STOCK["phosh"])) != 3:
        raise ValueError("Изменилась обёртка Fleur")
    return script.replace(str(STOCK["phosh"]), shlex.quote(str(path)))


def publish(name, key, result):
    path = output(name, key)
    if name == "phosh":
        wrapper(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Публикуем лишь после тестов. Повторная проверка закрывает гонку с dpkg.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        new = Path(tmp) / path.name
        shutil.copyfile(result, new, follow_symlinks=False)
        if new.is_symlink():
            raise ValueError("Результат не должен быть ссылкой")
        new.chmod(0o755 if name == "phosh" else 0o644)
        meta = new.with_suffix(".ready")
        meta.write_text(" ".join([*key, digest(new)]) + "\n")
        if installed(name) != key:
            raise RuntimeError(f"{name}: версия изменилась во время сборки")
        new.replace(path)
        meta.replace(path.with_suffix(".ready"))


def launch(name, args):
    shell = FLEUR if os.access(FLEUR, os.X_OK) else STOCK["phosh"]
    cmd = [str(shell) if name == "phosh" else "/usr/bin/wireplumber", *args]
    if name == "pipewire":
        os.environ.pop("SPA_PLUGIN_DIR", None)
    try:
        key = installed(name)
        if ready(name, key):
            path = output(name, key)
            if name == "phosh":
                cmd = ["/bin/bash", "-c", wrapper(path), *cmd]
            else:
                os.environ["SPA_PLUGIN_DIR"] = f"{path.parent.parent}:{SPA}"
        else:
            print(f"{name}: для {key[0]} пока используется Debian", file=sys.stderr)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        print(f"{name}: запуск Debian, {err}", file=sys.stderr)
    os.execv(cmd[0], cmd)


def wifi():
    route = subprocess.run(["ip", "-4", "route", "get", "1.1.1.1"],
                           text=True, stdout=subprocess.PIPE)
    return route.returncode == 0 and " dev wlan0 " in route.stdout


def refresh():
    pending = {}
    failed = False
    for name in PACKAGES:
        try:
            key = installed(name)
            ok = ready(name, key)
            print(name, key[0], "OK" if ok else "нужна сборка")
            if not ok:
                pending[name] = key
        except (OSError, ValueError, subprocess.CalledProcessError) as err:
            print(err, file=sys.stderr)
            failed = True
    if not pending:
        return int(failed)
    if not wifi():
        print("Ждём Wi-Fi на wlan0")
        return 0
    indexes()
    # После прерванной сборки не оставляем распакованное дерево на накопителе.
    stage = CACHE / "work"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    if shutil.disk_usage(CACHE).free < (3 if "phosh" in pending else 1) * 1024**3:
        raise RuntimeError("Недостаточно свободного места для сборки")
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        work = Path(tmp)
        usr = sysroot(work, "phosh" in pending)
        for name, key in pending.items():
            try:
                result = build(work, usr, name, key[1])
                publish(name, key, result)
                print(name, key[0], "готово к следующему запуску")
            except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as err:
                print(name, err, file=sys.stderr)
                failed = True
    return int(failed)


if __name__ == "__main__":
    action = sys.argv[1]
    if action in PACKAGES:
        launch(action, sys.argv[2:])
    if action != "refresh" or not os.getuid():
        sys.exit("Ожидалась команда refresh от пользователя phosh")
    CACHE.mkdir(parents=True, exist_ok=True)
    with (CACHE / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        sys.exit(refresh())
