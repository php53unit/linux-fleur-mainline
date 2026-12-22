#!/usr/bin/env python3
"""Проверяет связывание LTE как внешнего модуля. Модуль всегда отказывает в загрузке."""
import argparse
from pathlib import Path
import re
import runpy
import shutil
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('kernel-source', 'kernel-build', 'objects', 'workdir'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--cross-compile', default='aarch64-linux-gnu-')
    args = p.parse_args()
    out = args.workdir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        p.error('Каталог workdir должен быть пустым')
    names = list(runpy.run_path(str(Path(__file__).with_name('build-objects.py')))['OBJECTS'])
    for name in names:
        shutil.copyfile(args.objects / (name + '.c'), out / (name + '.c'))
    for file, fn, kind in (
        ('ccci_core', 'ccci_init', 'subsys_initcall'),
        ('ccci_util_lib_main', 'ccci_util_init', 'subsys_initcall'),
        ('ccci_auxadc', 'ccci_auxadc_init', 'module_init'),
        ('modem_sys1', 'modem_cd_init', 'module_init'),
    ):
        path = out / (file + '.c')
        text = path.read_text()
        marker = f'{kind}({fn});'
        if marker not in text:
            raise ValueError('Нет точки инициализации ' + marker)
        text = text.replace('static int __init ' + fn + '(void)',
                            'int __init fleur_' + fn + '(void)').replace(marker, '')
        path.write_text(text)
    (out / 'fleur_entry.c').write_text("""// SPDX-License-Identifier: GPL-2.0-only
#include <linux/init.h>
#include <linux/module.h>
#include <linux/errno.h>
extern int fleur_ccci_init(void);
extern int fleur_ccci_util_init(void);
extern int fleur_ccci_auxadc_init(void);
extern int fleur_modem_cd_init(void);
/* Сохраняем ссылки для modpost. Без отката загрузка запрещена. */
static volatile bool fleur_allow_init;
static int __init fleur_probe_init(void)
{
	int ret;
	if (!fleur_allow_init)
		return -EOPNOTSUPP;
	ret = fleur_ccci_util_init();
	if (ret) return ret;
	ret = fleur_ccci_init();
	if (ret) return ret;
	ret = fleur_ccci_auxadc_init();
	if (ret) return ret;
	return fleur_modem_cd_init();
}
module_init(fleur_probe_init);
MODULE_LICENSE("GPL");
""")
    flags = (args.objects / 'Makefile').read_text().splitlines()[1]
    (out / 'Makefile').write_text('obj-m := fleur_ccci.o\nfleur_ccci-y := fleur_entry.o '
        + ' '.join(n + '.o' for n in names) + '\n' + flags + '\n')
    result = subprocess.run(['make', '-j4', '-C', str(args.kernel_source.resolve()),
        'O=' + str(args.kernel_build.resolve()), 'ARCH=arm64',
        'CROSS_COMPILE=' + args.cross_compile, 'M=' + str(out),
        'KBUILD_MODPOST_WARN=1', 'modules'], stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True)
    (out / 'build.log').write_text(result.stdout)
    if result.returncode:
        print(result.stdout[-3000:])
        raise SystemExit(result.returncode)
    missing = sorted(set(re.findall(r'modpost: "([^"]+)" .* undefined!', result.stdout)))
    print('Неэкспортированные или отсутствующие символы:', *missing, sep='\n')
    print('Загрузка запрещена. Журнал:', out / 'build.log')
    if missing:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
