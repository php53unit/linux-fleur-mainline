/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/platform_device.h>

static struct platform_device *client267;

static int add267(void)
{
	struct device_node *np = of_find_node_by_path("/wifi@18000000");
	int rc;

	/* В DT гостя есть только ссылка на пул. Ресурсы AXI не создаём. */
	if (!np || !of_machine_is_compatible("linux,dummy-virt") ||
	    of_device_is_available(np) || of_property_read_bool(np, "reg") ||
	    of_property_read_bool(np, "interrupts") ||
	    of_property_read_bool(np, "interrupts-extended")) {
		of_node_put(np);
		return -ENODEV;
	}
	client267 = platform_device_alloc("CONNAC", PLATFORM_DEVID_NONE);
	if (!client267) {
		of_node_put(np);
		return -ENOMEM;
	}
	client267->dev.of_node = np;
	rc = platform_device_add(client267);
	if (rc)
		platform_device_put(client267);
	return rc;
}

static int submit267(struct emimpu_region_t *r)
{
	int rc = miel_submit(&bounds, r, &bus264);

	if (r && r->rg_num == 18 && rc == -EACCES && bus264.locked && received264 == 4)
		pr_info("MIEL19 V267 second_wifi=denied stored=4\n");
	return rc;
}
