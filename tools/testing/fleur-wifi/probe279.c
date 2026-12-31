// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include "miel-wmt.h"

static int calls;
static int result;

/* Локальная подмена только внутри пробы. Символ не экспортируем. */
int miel_pwrap_radio(struct miel_radio *out)
{
	calls++;
	if (!result)
		*out = (struct miel_radio){};
	return result;
}

static int __init probe279_init(void)
{
	struct device_node *conn, *wifi;
	struct miel_radio power;
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	conn = of_find_node_by_path("/consys@18002000");
	wifi = of_find_node_by_path("/wifi@18000000");
	if (!conn || !wifi)
		goto out;
	for (result = -EACCES; ; result = 0) {
		calls = 0;
		memset(&power, 0xff, sizeof(power));
		/* Повторяем внешнюю проверку Wi-Fi из mtk_wmt_probe. */
		ret = of_device_is_compatible(wifi, "mediatek,wifi") &&
			of_device_is_available(wifi) ?
			miel_wmt_preflight(conn, wifi, 0, &power) : -ENODEV;
		pr_info("PROBE279 model=%d calls=%d ret=%d vcn18=%d\n",
			result, calls, ret, ret ? -1 : power.vcn18);
		if (!result)
			break;
	}
out:
	of_node_put(wifi);
	of_node_put(conn);
	return -ENODEV;
}
module_init(probe279_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt WMT power preflight check");
