#!/usr/bin/env python3
"""Проверяет связывание CCCI с экспортами заданного ядра. Модуль не загружает."""
import argparse
from pathlib import Path
import shutil
import re
import subprocess

HERE = Path(__file__).resolve().parent
DRIVER = HERE.parents[2] / "drivers/net/wwan/fleur_ccci"

ENTRY = """// SPDX-License-Identifier: GPL-2.0-only
#include <linux/init.h>
#include <linux/module.h>
#include <linux/errno.h>
#include "fleur-platform.h"
extern int fleur_ccci_init(void);
extern int fleur_ccci_util_init(void);
extern int fleur_ccci_auxadc_init(void);
extern int fleur_modem_cd_init(void);
static int __init fleur_audit_init(void)
{
	int ret;

	/* Проверочный модуль не имеет поставщика платформы. */
	if (!fleur_ccci_platform_ready())
		return -EOPNOTSUPP;
	ret = fleur_ccci_util_init();
	if (ret)
		return ret;
	ret = fleur_ccci_init();
	if (ret)
		return ret;
	ret = fleur_ccci_auxadc_init();
	if (ret)
		return ret;
	return fleur_modem_cd_init();
}
module_init(fleur_audit_init);
MODULE_LICENSE("GPL");
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel-source", type=Path, required=True)
    parser.add_argument("--kernel-build", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--runtime", action="store_true", help="собрать раздельные модули для последующей привязки поставщика")
    parser.add_argument("--recover-inert", action="store_true",
                        help="собрать отдельный экземпляр после отказа stage=-3")
    parser.add_argument("--cross-compile", default="aarch64-linux-gnu-")
    args = parser.parse_args()
    out = args.workdir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error("workdir должен быть пустым")
    for source in DRIVER.rglob("*"):
        if source.name == "fleur-ccci-init.c":
            continue
        if source.is_file() and (source.suffix in (".c", ".h") or source.name == "Makefile"):
            target = out / source.relative_to(DRIVER)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    # Точки входа вызываются единым координатором при встроенной сборке.
    # Для проверки модуля координатор заменяется отдельной точкой входа.
    for file, fn in (
        ("ccci_core", "fleur_ccci_init"),
        ("ccci_util_lib_main", "fleur_ccci_util_init"),
        ("ccci_auxadc", "fleur_ccci_auxadc_init"),
        ("modem_sys1", "fleur_modem_cd_init"),
    ):
        if f"int __init {fn}(void)" not in (out / (file + ".c")).read_text():
            raise ValueError(f"Не найдена точка входа {fn}")
    entry = ENTRY
    if args.runtime:
        # После частичной регистрации откат штатных глобальных объектов
        # не реализован. Модуль остаётся загруженным, состояние видно в sysfs.
        entry = r"""// SPDX-License-Identifier: GPL-2.0-only
#include <linux/init.h>
#include <linux/module.h>
#include <linux/errno.h>
#include "fleur-platform.h"
extern int fleur_ccci_init(void);
extern int fleur_ccci_util_init(void);
extern int fleur_ccci_auxadc_init(void);
extern int fleur_modem_cd_init(void);
static int stage;
module_param(stage, int, 0444);
static int __init fleur_module_init(void)
{
	int ret;

	/* Повторная регистрация глобальных объектов запрещена. */
	if (fleur_ccci_util_is_ready())
		return -EBUSY;
	/* До первого изменения глобального состояния требуем поставщика. */
	if (!fleur_ccci_platform_ready())
		return -EOPNOTSUPP;
	ret = fleur_ccci_util_init();
	if (ret)
		return ret;
	if (!ret) {
		stage = 1;
		ret = fleur_ccci_init();
	}
	if (!ret) {
		stage = 2;
		ret = fleur_ccci_auxadc_init();
	}
	if (!ret) {
		stage = 3;
		ret = fleur_modem_cd_init();
	}
	if (ret) {
		pr_err("fleur-ccci: init failed at stage %d: %d\n", stage, ret);
		/* Зарегистрированные глобальные объекты должны остаться живы. */
		stage = -stage;
		return 0;
	}
	stage = 4;
	return 0;
}
module_init(fleur_module_init);
/* Выгрузка запрещена до реализации полного завершения CCCI. */
MODULE_LICENSE("GPL");
"""
    (out / "fleur-entry.c").write_text(entry)
    makefile = (out / "Makefile").read_text()
    makefile = makefile.replace("obj-$(CONFIG_FLEUR_CCCI) += fleur-ccci.o",
                                "obj-m += fleur-ccci.o")
    makefile = makefile.replace("\tfleur-ccci-init.o " + chr(92) + "\n", "")
    makefile = makefile.replace("fleur-ccci-y := ", "fleur-ccci-y := fleur-entry.o ", 1)
    # Внешняя сборка обходит Kconfig, но должна использовать настройки Fleur.
    makefile += "\nccflags-y += -DCONFIG_FLEUR_CCCI=1\n"
    if args.runtime:
        # Встроенный CCCI уже экспортирует интерфейс владения.
        symvers = args.kernel_build / "Module.symvers"
        exports = {line.split()[1] for line in symvers.read_text().splitlines()
                   if len(line.split()) >= 2}
        makefile = makefile.replace("\tfleur-platform.o " + chr(92) + "\n", "")
        if "fleur_ccci_platform_register" not in exports:
            makefile += "\nobj-m += fleur-ownership.o\nfleur-ownership-y := fleur-platform.o\n"
        else:
            # Используем общее состояние платформы ядра. Повторный экспорт
            # функций CCCI запрещён modpost, поэтому убираем его из копий.
            pattern = re.compile(r"EXPORT_SYMBOL(?:_GPL)?\(\s*(\w+)\s*\);")
            for source in out.rglob("*.c"):
                if source.name == "fleur-platform.c":
                    continue
                content = source.read_text()
                content = pattern.sub(
                    lambda match: "/* Экспорт уже принадлежит ядру. */"
                    if match.group(1) in exports else match.group(0), content)
                source.write_text(content)
    if args.recover_inert:
        if not args.runtime:
            parser.error("--recover-inert требует --runtime")
        # Старый экземпляр оставил только инфраструктуру без driver_modem.
        # Новые имена нужны для отдельных class/proc/kobject.
        replacements = {
            "ccci_auxadc.c": {'"ccci_auxadc"': '"ccci_auxadc_v3"'},
            "ccci_core.c": {'"ccci_node"': '"ccci_node_v3"'},
            "ccci_util_lib_sys.c": {'"ccci"': '"ccci_v3"'},
            "ccci_private_log.c": {'"ccci_log"': '"ccci_log_v3"',
                                   '"ccci_dump"': '"ccci_dump_v3"'},
            "ccci_util_broadcast.c": {'"ccci_md_sta"': '"ccci_md_sta_v3"',
                                     '"ccci_mdx_sta"': '"ccci_mdx_sta_v3"',
                                     '"ccci_md%d_sta"': '"ccci_md%d_sta_v3"'},
        }
        for name, mapping in replacements.items():
            path = out / name
            data = path.read_text()
            for old, new in mapping.items():
                data = data.replace(old, new)
            path.write_text(data)
        entry = (out / "fleur-entry.c").read_text()
        entry = entry.replace("#include <linux/errno.h>",
                              "#include <linux/errno.h>\n#include <linux/platform_device.h>")
        entry = entry.replace('\tif (fleur_ccci_util_is_ready())\n\t\treturn -EBUSY;', '\tif (!fleur_ccci_util_is_ready() ||\n\t    driver_find("driver_modem", &platform_bus_type))\n\t\treturn -EBUSY;')
        (out / "fleur-entry.c").write_text(entry)
        makefile = makefile.replace("fleur-ccci.o", "fleur-ccci-v3.o")
        makefile = makefile.replace("fleur-ccci-y", "fleur-ccci-v3-y")
    (out / "Makefile").write_text(makefile)
    command = ["make", "-j4", "-C", str(args.kernel_source.resolve()),
               "O=" + str(args.kernel_build.resolve()), "ARCH=arm64",
               "CROSS_COMPILE=" + args.cross_compile, "M=" + str(out), "modules"]
    with (out / "build.log").open("w") as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    print(f"Код сборки {result.returncode}, журнал {out / 'build.log'}")
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
