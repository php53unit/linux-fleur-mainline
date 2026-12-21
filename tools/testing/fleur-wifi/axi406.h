// SPDX-License-Identifier: GPL-2.0-only
#include <linux/of_address.h>
#include <linux/platform_device.h>

/* Окно лежит в хвосте RAM QEMU за пределом mem=8192M.
 * Собственных регистров или IRQ устройство телефона здесь не получает. */
static struct platform_device *client267;

static int add267(void)
{
	struct device_node *np;
	struct resource csr;
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	np = of_find_node_by_path("/wifi@18000000");
	if (!np)
		return -ENODEV;
	if (of_device_is_available(np) || of_address_to_resource(np, 0, &csr) ||
	    csr.start != 0x240100000ULL || resource_size(&csr) != SZ_1M ||
	    of_property_present(np, "interrupts") ||
	    of_property_present(np, "interrupts-extended")) {
		of_node_put(np);
		return -ENODEV;
	}
	client267 = platform_device_alloc("CONNAC", PLATFORM_DEVID_NONE);
	if (!client267) {
		of_node_put(np);
		return -ENOMEM;
	}
	client267->dev.of_node = np;
	ret = platform_device_add_resources(client267, &csr, 1);
	if (!ret)
		ret = platform_device_add(client267);
	if (ret)
		platform_device_put(client267);
	return ret;
}
