#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Отдельные индексы APT и сборка Miel без установки зависимостей в Debian."""

import hashlib
import os
from pathlib import Path
import shlex
import subprocess
from concurrent.futures import ThreadPoolExecutor

KIT = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache/miel-audio"
BASE_DEPS = """bash coreutils sed diffutils mawk findutils grep gzip bzip2 xz-utils tar dpkg perl-base dash
binutils pkgconf libasound2-dev libudev-dev
gcc libc6-dev dpkg-dev make patch meson ninja-build file""".split()
PHOSH_DEPS = """libappstream-dev libcallaudio-dev libgmobile-dev libsecret-1-dev
libsystemd-dev libfeedback-dev libgcr-3-dev libgnome-bluetooth-3.0-dev libglib2.0-dev
libgnome-desktop-3-dev libgtk-3-dev libgudev-1.0-dev libhandy-1-dev
libmm-glib-dev libnm-dev libpam0g-dev libpolkit-agent-1-dev libpulse-dev
libupower-glib-dev libwayland-dev libecal2.0-dev libedataserver1.2-dev
libsoup-3.0-dev gsettings-desktop-schemas-dev wayland-protocols gettext libadwaita-1-dev""".split()


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def indexes():
    for folder in ("lists/partial", "archives/partial", "files", "empty"):
        (CACHE / folder).mkdir(parents=True, exist_ok=True)
    (CACHE / "status").touch()
    os.chdir(CACHE)
    os.environ.update(APT_CONFIG=str(CACHE / "apt.conf"), LC_ALL="C")
    # Не используем источники, хуки или базы установленной системы.
    Path("apt.conf").write_text(f'''Dir::Etc::main "/dev/null";
Dir::Etc::parts "{CACHE}/empty";
Dir::Etc::sourcelist "{CACHE}/sources.list";
Dir::Etc::sourceparts "{CACHE}/empty";
Dir::Etc::preferences "/dev/null";
Dir::Etc::preferencesparts "{CACHE}/empty";
Dir::State "{CACHE}";
Dir::State::status "{CACHE}/status";
Dir::Cache "{CACHE}";
Dir::Log "{CACHE}";
Acquire::Languages "none";
Acquire::Retries "2";
Acquire::ForceIPv4 "true";
APT::Update::Error-Mode "any";
''')
    with Path("sources.list").open("w") as out:
        for kind in ("deb", "deb-src"):
            for suite in ("trixie", "trixie-updates", "trixie-security"):
                repo = "debian-security" if suite == "trixie-security" else "debian"
                print(kind, "[signed-by=/usr/share/keyrings/debian-archive-keyring.gpg]",
                      f"https://deb.debian.org/{repo}", suite, "main", file=out)
    subprocess.run(["apt-get", "update"], check=True)


def fetch(line):
    url, name, size, checksum = shlex.split(line)
    if (not url.startswith("https://deb.debian.org/") or Path(name).name != name
            or not checksum.startswith("SHA256:") or not int(size)):
        raise ValueError(line)
    dest = CACHE / "files" / name
    if not dest.is_file() or digest(dest) != checksum[7:]:
        subprocess.run(["curl", "-4", "--interface", "if!wlan0", "-fsSL", "--proto", "=https",
                        "--retry", "3", "--max-time", "180", "-o", dest, url], check=True)
        if digest(dest) != checksum[7:]:
            raise ValueError(f"SHA256: {name}")
    return dest


def archives(*args):
    cmd = ["apt-get", "-o", "Acquire::ForceHash=sha256", "--print-uris", *args]
    plan = subprocess.check_output(cmd, text=True).splitlines()
    files = [line for line in plan if line.startswith("'")]
    if not files:
        raise RuntimeError("APT не нашёл архивы")
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(fetch, files))


def sysroot(work, phosh):
    deps = BASE_DEPS + (PHOSH_DEPS if phosh else [])
    files = archives("-y", "--no-install-recommends", "install", *deps)
    root = work / "root"
    root.mkdir()
    print(f"Подготовка среды из {len(files)} архивов", flush=True)
    for package in files:
        subprocess.run(["dpkg-deb", "-x", package, root], check=True)
    # Сценарии postinst и update-alternatives не запускаются.
    for name, target in (("awk", "mawk"), ("cc", "gcc"), ("sh", "dash")):
        link = root / "usr/bin" / name
        link.unlink(missing_ok=True)
        link.symlink_to(target)
    return root / "usr"


def sandbox(work, usr, name, source=None):
    cmd = ["bwrap", "--unshare-all", "--new-session", "--die-with-parent",
           "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
           "--setenv", "HOME", "/tmp", "--setenv", "LC_ALL", "C.UTF-8",
           "--ro-bind", usr, "/usr", "--symlink", "usr/bin", "/bin",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/sbin", "/sbin",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--ro-bind", KIT, "/kit", "--chdir", "/work"]
    if source:
        cmd += ["--ro-bind", source, "/source", "--bind", work, "/work"]
        script = "build.sh"
    else:
        cmd += ["--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", work, "/work"]
        script = "check.sh"
    subprocess.run([*cmd, "/bin/bash", "/kit/" + script, name], check=True)


def build(work, usr, name, version):
    source = work / (name + "-source")
    source.mkdir()
    for path in archives("--only-source", "source", f"{name}={version}"):
        os.link(path, source / path.name)
    target = work / name
    target.mkdir()
    sandbox(target, usr, name, source)
    sandbox(target, "/usr", name)
    return target / "result"
