#!/usr/bin/env python3
"""Воспроизводимая проверка компиляции и связывания встроенного драйвера ECCCI. Телефон не изменяется."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import urllib.request

HERE = Path(__file__).resolve().parent
OBJECTS = {
    'boot_mode': 'boot-mode.c',
    'ccci_core': 'ccci_core.c', 'ccci_modem': 'ccci_modem.c',
    'ccci_bm': 'ccci_bm.c', 'modem_sys1': 'modem_sys1.c',
    'ccci_fsm': 'fsm/ccci_fsm.c', 'ccci_fsm_scp': 'fsm/ccci_fsm_scp.c', 'ccci_ringbuf': 'hif/ccci_ringbuf.c',
    'ccci_hif_ccif': 'hif/ccci_hif_ccif.c',
    'ccci_hif_dpmaif': 'hif/ccci_hif_dpmaif.c', 'dpmaif_drv': 'hif/dpmaif_drv.c',
    'ccci_hif': 'hif/ccci_hif.c', 'ccci_hif_cldma': 'hif/ccci_hif_cldma.c',
    'ap_md_reg_dump_6781': 'mt6785/ap_md_reg_dump_6781.c',
    'ccci_fsm_sys': 'fsm/ccci_fsm_sys.c', 'mdee_dumper_v1': 'fsm/mdee_dumper_v1.c',
    'mdee_dumper_v2': 'fsm/mdee_dumper_v2.c', 'port_ipc': 'port/port_ipc.c',
    'ccmni': 'ccmni/ccmni.c', 'ccci_fsm_ioctl': 'fsm/ccci_fsm_ioctl.c',
    'udc': 'udc/udc.c', 'ccci_platform': 'mt6785/ccci_platform.c', 'ccci_auxadc': 'ccci_auxadc.c',
    'md_sys1_platform': 'mt6785/md_sys1_platform.c',
    **{name: 'util/' + name + '.c' for name in [
        'ccci_private_log', 'ccci_util_ld_md_errno', 'ccci_util_broadcast', 'ccci_util_lib_fo',
        'ccci_util_lib_load_img', 'ccci_util_lib_sys', 'ccci_util_lib_main', 'ccci_util_lib_time']},
    **{name: 'fsm/' + name + '.c' for name in [
        'ccci_fsm_ee', 'ccci_fsm_monitor', 'ccci_fsm_poller',
        'mdee_dumper_v3', 'mdee_dumper_v5']},
    **{name: 'port/' + name + '.c' for name in [
        'port_cfg', 'port_char', 'port_ctlmsg', 'port_misc', 'port_net',
        'port_poller', 'port_proxy', 'port_rpc', 'port_smem', 'port_sysmsg', 'port_udc']},
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel-source', type=Path, required=True)
    parser.add_argument('--kernel-build', type=Path, required=True)
    parser.add_argument('--workdir', type=Path, required=True, help='Новый пустой каталог')
    parser.add_argument('--cross-compile', default='aarch64-linux-gnu-')
    args = parser.parse_args()
    work = args.workdir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        parser.error('Каталог сборки должен быть пустым')
    manifest = json.loads((HERE / 'sources.json').read_text())
    base = 'https://raw.githubusercontent.com/MiCode/Xiaomi_Kernel_OpenSource/' + manifest['revision'] + '/'
    jobs = [('drivers/misc/mediatek/eccci/' + name, sha, work / 'src' / name)
            for name, sha in manifest['eccci'].items()]
    jobs += [(item['path'], item['sha'], work / 'include' / name)
             for name, item in manifest['headers'].items()]
    jobs += [(item['path'], item['sha'], work / 'src' / name)
             for name, item in manifest['external'].items()]

    def fetch(job):
        name, sha, dest = job
        with urllib.request.urlopen(base + name, timeout=45) as response:
            data = response.read()
        # Git учитывает заголовок blob при вычислении SHA-1.
        digest = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        if digest != sha:
            raise ValueError('Не совпадает Git SHA: ' + name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(fetch, jobs))
    for patch in ['linux-6.16-hif.patch', 'linux-6.16-core.patch', 'linux-6.16-fsm.patch', 'linux-6.16-modem.patch', 'linux-6.16-extra.patch', 'linux-6.16-ports.patch', 'linux-6.16-ccmni.patch', 'linux-6.16-dumper.patch', 'linux-6.16-util.patch', 'linux-6.16-platform.patch', 'linux-6.16-map.patch', 'linux-6.16-errno.patch', 'linux-6.16-mbim.patch', 'linux-6.16-optional.patch', 'linux-6.16-irq.patch', 'linux-6.16-diagnostics.patch', 'linux-6.16-pg-debug.patch', 'linux-6.16-sim-switch.patch', 'linux-6.16-spm-read.patch', 'linux-6.16-live-dt.patch']:
        with (HERE / patch).open('rb') as stream:
            subprocess.run(['patch', '--batch', '--forward', '-p1', '-d', str(work / 'src')], stdin=stream, check=True)
    shutil.copyfile(HERE / 'boot-mode.c', work / 'src' / 'boot-mode.c')
    build = work / 'objects'
    build.mkdir()
    for name, source in OBJECTS.items():
        shutil.copyfile(work / 'src' / source, build / (name + '.c'))
    includes = [work / 'src' / p for p in ['mt6785', 'inc', 'hif', '', 'fsm', 'mixdev', 'mt6768', 'mt6833', 'mt6853', 'port', 'ccmni', 'util', 'udc', 'udc/udc_lib_inc']]
    includes += [work / 'include', work / 'include/mt-plat']
    flags = ' '.join('-I' + str(p) for p in includes)
    (build / 'Makefile').write_text('obj-y := ' + ' '.join(n + '.o' for n in OBJECTS) + '\nccflags-y += ' + flags + ' -DCCCI_PLATFORM_MT6781 -DCONFIG_MACH_MT6781=1 -DCONFIG_MTK_PMIC_CHIP_MT6358=1\n')
    subprocess.run(['make', '-C', str(args.kernel_source.resolve()), 'O=' + str(args.kernel_build.resolve()),
                    'ARCH=arm64', 'CROSS_COMPILE=' + args.cross_compile, 'M=' + str(build),
                    *[name + '.o' for name in OBJECTS]], check=True)
    # Встроенный код содержит несколько initcall, поэтому собирается без MODULE.
    subprocess.run([args.cross_compile + 'ld', '-r', '-o', str(work / 'eccci-combined.o'),
                    *[str(build / (name + '.o')) for name in OBJECTS]], check=True)


if __name__ == '__main__':
    main()
