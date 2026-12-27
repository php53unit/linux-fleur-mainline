#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Собрать кандидат загрузки A. Устройство не используется."""
import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path

from build import HERE, boot, check, contents, root_map
from build_move import pack_ram

DONOR = "7ec63aa6e8e773363624c654fe4bb653fb62c9169e6783ab3aae035431341832"
SERVICE = "0c5000e9fd38c65ad635fbe1d54a4baf19a9a557ea56db709182947a82e91c30"
KERNEL = "13588a313eaa48d751a880345f5a33e298cc4039856e4933bb7596711e4fb2bf"


def replace_once(data, old, new):
    check(data.count(old) == 1, "неоднозначная замена в initramfs")
    return data.replace(old, new)


def make(donor, service, folder, trace=False, modules=None):
    check(sha256(donor).hexdigest() == DONOR, "эталон B")
    check(sha256(service).hexdigest() == SERVICE, "сервисный A")
    _, ram, _ = boot.unpack(donor)
    kernel, service_ram, dt = boot.unpack(service)
    check(sha256(gzip.decompress(kernel)).hexdigest() == KERNEL, "ядро UFS")
    original, _ = boot.entries(gzip.decompress(ram))
    files = contents(ram)
    layout = (folder / "map").read_bytes()
    uuid = (folder / "root.uuid").read_text().strip()
    manifest = root_map(layout.decode(), uuid)
    hashes = (folder / "move.hashes").read_bytes()
    check(len(hashes) == ((int(layout.split()[4])*512 + (4 << 20)-1)//(4 << 20))*32,
          "таблица блоков")
    for name in ("miel-ufs-start", "miel-ufs-clocks"):
        data = (folder / "mod" / (name + ".ko")).read_bytes()
        check(b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in data and
              b"name=" + name.replace("-", "_").encode() + b"\0" in data, name)
        files[name + ".ko"] = (0o100600, data)
    files["move-io"] = (0o100755, (folder / "move-io").read_bytes())
    files["move.hashes"] = (0o100400, hashes)
    files["root-map"] = (0o100400, manifest)
    files["newroot"] = (0o40755, b"")
    if modules is not None:
        # Только модули с проверкой слота. Остальные остаются из проверенного образа B.
        paths = (
            "pwrap/miel-pwrap", "cpu/miel-freq", "sspm/miel-sspm-link",
            "sspm/miel-sspm-ctrl", "v378/miel-observe351", "v390/vcn390",
            "v391/prov391", "spm/miel-spm-diag", "conn/conn405", "emi/miel-emi",
            "scpsys/miel-wifi-resources",
        )
        for path in paths:
            name = Path(path).name + ".ko"
            data = (modules / (path + ".ko")).read_bytes()
            check(data[:4] == b"\x7fELF" and data[18:20] == b"\xb7\x00" and
                  b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in data and
                  b"androidboot.slot_suffix=_a" in data and
                  b"androidboot.slot_suffix=_b" not in data and name in files,
                  "модуль A " + name)
            if name == "conn405.ko":
                check(b"bt411_enable\0" in data and b"bt411_state\0" in data,
                      "транспорт Bluetooth не собран")
            files[name] = (files[name][0], data)
    cellular = (HERE.parent.parent / "fleur-lte/fleur-cellular-start.py").read_bytes()
    check(sha256(cellular).hexdigest() == "d20bb046d4225386b97f3ddb18da8a92e72e0622ec269941a09e2ec6da8fb0fa",
          "исходный поставщик LTE")
    start = cellular.index(b'    for path in ("/proc/cmdline"')
    end = cellular.index(b'    hashes = json.loads', start)
    cellular = cellular[:start] + (HERE / "root-cellular-guard.txt").read_bytes() + cellular[end:]
    compile(cellular, "fleur-cellular-start.py", "exec")
    files["ufs-cellular.py"] = (0o100400, cellular)
    files["lib/libzstd.so.1"] = (0o100755, (folder / "zstd/usr/lib/aarch64-linux-gnu/libzstd.so.1").read_bytes())
    files["platform"] = (0o100600, (HERE / "root-platform.sh").read_bytes())
    files["check"] = (0o100600, (HERE / "root-check.sh").read_bytes())
    for name in ("root-cellular-restore.py", "root-cellular-restore.service",
                 "root-cellular-start.conf", "root-boot-report.service", "root-boot-report.sh"):
        files[name] = (0o100600, (HERE / name).read_bytes())
    init = files["init"][1]
    begin = init.index(b"if awk '{for(i=1;i<=NF;i++)")
    end = init.index(b"miel_boot_stage sd-root")
    hardware = init[begin:end]
    hardware = hardware.replace(b"androidboot.slot_suffix=_b", b"androidboot.slot_suffix=_a")
    hardware = replace_once(hardware, b" && insmod /miel-sd.ko", b"")
    if modules is not None:
        hardware = replace_once(hardware, b"/check-memory &&",
                                b"sh /check-memory &&")
        hardware = b"set -x\n" + hardware
        hardware = hardware.rstrip()
        check(hardware.endswith(b"fi"), "конец блока оборудования")
        hardware = replace_once(hardware, b"insmod /miel-pwrap.ko power_key=1; then\n",
            b"insmod /miel-pwrap.ko power_key=1; then\n    set +x\n")
        hardware = hardware[:-2] + b'''
else
    set +x
    echo "MIEL HW GATE FAILED" >/dev/console
    dmesg | grep -iE "miel|fleur|ufs|wmt" | tail -50
fi

'''
        mode, diag = files["diag344"]
        files["diag344"] = (mode, replace_once(diag, b"androidboot.slot_suffix=_b",
                                                 b"androidboot.slot_suffix=_a"))
    prefix = init[:init.index("# При неоднозначном слоте".encode())]
    check(b"mount -t tmpfs" in prefix, "ранний init")
    guard = b"""
stop_root() {
    echo "MIEL-UFS STOP $1" >/dev/console
    while :; do busybox sleep 60; done
}
awk '{for(i=1;i<=NF;i++) if ($i ~ /^androidboot[.]slot_suffix=/) {n++;s=$i}
     else if ($i ~ /^androidboot[.]slot=/ && $i != "androidboot.slot=a") bad=1}
     END {exit !(n==1 && s=="androidboot.slot_suffix=_a" && !bad)}' /proc/cmdline || stop_root slot
if [ -r /proc/bootconfig ]; then
    if grep -E '^androidboot[.]slot(_suffix)?[[:space:]]*=' /proc/bootconfig |
       grep -Ev '^androidboot[.](slot_suffix[[:space:]]*=[[:space:]]*"_a"|slot[[:space:]]*=[[:space:]]*"a")$' >/dev/null; then
        stop_root bootconfig
    fi
fi
. /platform
mkdir -p /newroot || stop_root newroot
start_platform || stop_root platform
sh /check || stop_root rejected
[ -f /run/root-ready ] || stop_root root
"""
    # До switch_root каталоги systemd должны быть доступны непривилегированным службам.
    handoff = b"""
target=/newroot/usr/local/lib/fleur-lte/fleur-cellular-start.py
[ -f "$target" ] && [ ! -L "$target" ] || stop_root cellular
[ "$(sha256sum "$target" | cut -d' ' -f1)" = d20bb046d4225386b97f3ddb18da8a92e72e0622ec269941a09e2ec6da8fb0fa ] || stop_root cellular-version
mkdir -m 700 /run/fleur-ufs || stop_root cellular-dir
cp /root-map /run/fleur-ufs/root-map || stop_root cellular-map
cp /ufs-cellular.py /run/fleur-ufs/cellular.py || stop_root cellular-copy
mount -o bind /run/fleur-ufs/cellular.py "$target" || stop_root cellular-bind
mount -o remount,bind,ro "$target" || stop_root cellular-readonly
umask 022
mkdir -p /run/systemd/system || stop_root systemd-dir
chmod 755 /run/systemd /run/systemd/system || stop_root systemd-mode
[ ! -d /run/sshd ] || chmod 755 /run/sshd || stop_root sshd-mode
setup_cellular() {
    mkdir -p /run/systemd/system/fleur-cellular-start.service.d \
        /run/systemd/system/multi-user.target.wants || return 1
    cp /root-cellular-restore.py /run/fleur-ufs/restore.py || return 1
    cp /root-cellular-restore.service /run/systemd/system/fleur-ufs-cellular-restore.service || return 1
    cp /root-cellular-start.conf /run/systemd/system/fleur-cellular-start.service.d/90-ufs.conf || return 1
    chmod 644 /run/systemd/system/fleur-ufs-cellular-restore.service \
        /run/systemd/system/fleur-cellular-start.service.d/90-ufs.conf || return 1
    cp /root-boot-report.service /run/systemd/system/fleur-ufs-boot-report.service || return 1
    cp /root-boot-report.sh /run/fleur-ufs/boot-report.sh || return 1
    chmod 644 /run/systemd/system/fleur-ufs-boot-report.service || return 1
    ln -s /run/systemd/system/fleur-ufs-boot-report.service \
        /run/systemd/system/multi-user.target.wants/fleur-ufs-boot-report.service || return 1
    ln -s /run/systemd/system/fleur-ufs-cellular-restore.service \
        /run/systemd/system/multi-user.target.wants/fleur-ufs-cellular-restore.service
}
setup_cellular || echo "MIEL CELLULAR RUNTIME SETUP FAILED" >/dev/console
"""
    trace_end = b""
    if trace:
        service_files = contents(service_ram)
        files["usb-open"] = service_files["usb-open"]
        prefix += (HERE / "root-trace-start.sh").read_bytes()
        guard = replace_once(guard, b'echo "MIEL-UFS STOP $1" >/dev/console',
            b'echo "MIEL-UFS STOP $1"; dmesg | grep -iE "ufshcd|ufs-mtk|watchdog|panic|I/O error" | tail -35 || :')
        guard = replace_once(guard, b'start_platform || stop_root platform',
            b'echo "MIEL TRACE PLATFORM"\nstart_platform || stop_root platform')
        guard = replace_once(guard, b'sh /check || stop_root rejected',
            b'echo "MIEL TRACE CHECK"\nsh /check || stop_root rejected')
        hardware = b'echo "MIEL TRACE HARDWARE"\n' + hardware
        trace_end = (HERE / "root-trace-end.sh").read_bytes()
    files["init"] = (files["init"][0], prefix + guard + hardware + handoff + trace_end +
                     b'echo "MIEL-UFS SWITCH" >/dev/console\nexec /handoff\n')
    mode, data = files["start407"]
    files["start407"] = (mode, replace_once(data, b"androidboot.slot_suffix=_b", b"androidboot.slot_suffix=_a"))
    ram = pack_ram(files, original)
    result = boot.pack(service, kernel, ram, dt)
    k, r, d = boot.unpack(result)
    check(files["newroot"][0] == 0o40755 and
          files["init"][1].index(b"mkdir -p /newroot") < files["init"][1].index(b"sh /check"),
          "каталог для монтирования корня")
    check(k == kernel and d == dt and contents(r) == files and
          boot.pack(result, k, r, d) == result, "проверка образа")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("donor", "service", "folder", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--trace", action="store_true", help="включить журнал USB")
    p.add_argument("--modules", type=Path, help="каталог модулей с проверкой слота A")
    a = p.parse_args()
    data = make(a.donor.read_bytes(), a.service.read_bytes(), a.folder, a.trace, a.modules)
    with open(a.output, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(data)
    print("MIEL ROOT A", len(data), sha256(data).hexdigest())
