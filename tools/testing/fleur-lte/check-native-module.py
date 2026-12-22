#!/usr/bin/env python3
"""Проверяет связывание CCCI с экспортами заданного ядра. Модуль не загружает."""
import argparse
from pathlib import Path
import shutil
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
    parser.add_argument("--cross-compile", default="aarch64-linux-gnu-")
    args = parser.parse_args()
    out = args.workdir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error("workdir должен быть пустым")
    for source in DRIVER.rglob("*"):
        if source.is_file() and (source.suffix in (".c", ".h") or source.name == "Makefile"):
            target = out / source.relative_to(DRIVER)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    for file, fn, kind in (
        ("ccci_core", "ccci_init", "subsys_initcall"),
        ("ccci_util_lib_main", "ccci_util_init", "subsys_initcall"),
        ("ccci_auxadc", "ccci_auxadc_init", "module_init"),
        ("modem_sys1", "modem_cd_init", "module_init"),
    ):
        path = out / (file + ".c")
        source = path.read_text()
        marker = f"{kind}({fn});"
        declaration = f"static int __init {fn}(void)"
        if marker not in source or declaration not in source:
            raise ValueError(f"Не найдена точка входа {fn}")
        path.write_text(source.replace(declaration, f"int __init fleur_{fn}(void)")
                        .replace(marker, ""))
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
    makefile = makefile.replace("fleur-ccci-y := ", "fleur-ccci-y := fleur-entry.o ", 1)
    if args.runtime:
        makefile = makefile.replace("	(fleur-platform.o)", "	(fleur-platform.o)")
        makefile = makefile.replace("	fleur-platform.o " + chr(92) + "\n", "")
        makefile += "\nobj-m += fleur-ownership.o\nfleur-ownership-y := fleur-platform.o\n"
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
