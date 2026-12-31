/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_UFS_A_H
#define MIEL_UFS_A_H
#ifndef MIEL_UFS_A_TEST
#include <linux/device.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/string.h>
#endif

/* Для A разрешаем только созданный поставщиком UFS и привязанный драйвер.
 * Исходный узел остаётся отключённым, как в рабочем дереве платы.
 */
static inline bool miel_ufs_a(void)
{
    struct device_node *np;
    struct platform_device *pdev;
    const char *args;
    const char key[] = "androidboot.slot_suffix=";
    const char wanted[] = "androidboot.slot_suffix=_a";
    const char sep[] = " \t\n\r";
    u32 reg[4];
    int len = 0;
    bool found = false, ok;

    if (!of_chosen || !of_machine_is_compatible("xiaomi,miel") ||
        !of_machine_is_compatible("mediatek,mt6781"))
        return false;
    args = of_get_property(of_chosen, "bootargs", &len);
    if (!args || len <= 1 || strnlen(args, len) != (size_t)(len - 1))
        return false;
    while (*args) {
        size_t n;

        args += strspn(args, sep);
        n = strcspn(args, sep);
        if (!strncmp(args, key, sizeof(key) - 1)) {
            if (found || n != sizeof(wanted) - 1 || memcmp(args, wanted, n))
                return false;
            found = true;
        }
        args += n;
    }
    if (!found)
        return false;
    np = of_find_node_by_path("/soc/ufshci@11270000");
    if (!np)
        return false;
    ok = of_device_is_available(np) &&
         of_device_is_compatible(np, "mediatek,mt6781-ufshci") &&
         !of_property_read_u32_array(np, "reg", reg, 4) &&
         reg[0] == 0 && reg[1] == 0x11270000 &&
         reg[2] == 0 && reg[3] == 0x2300;
    pdev = ok ? of_find_device_by_node(np) : NULL;
    of_node_put(np);
    if (!pdev)
        return false;
    ok = device_is_bound(&pdev->dev) && pdev->dev.driver &&
         !strcmp(pdev->dev.driver->name, "ufshcd-mtk");
    put_device(&pdev->dev);
    return ok;
}
#endif
