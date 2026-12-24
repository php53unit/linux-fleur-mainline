#include <linux/irqdomain.h>
#include <linux/of.h>

static int run184(void)
{
	struct device_node *node = of_find_compatible_node(NULL, NULL, "arm,gic-v3");
	struct irq_fwspec spec = {
		.fwnode = of_fwnode_handle(node),
		.param_count = 3,
		.param = { 0, 0x11d, 4 },
	};
	struct irq_domain *domain;
	unsigned long id = 0;
	unsigned int type = 0;
	int ret = -ENODEV;

	if (!node)
		return ret;
	/* Только перевод ячеек DT. Не выделяем линию и не программируем GIC. */
	domain = irq_find_matching_fwspec(&spec, DOMAIN_BUS_WIRED);
	if (domain && domain->ops->translate) {
		ret = domain->ops->translate(domain, &spec, &id, &type);
		if (!ret) {
			unsigned long unused_id;
			unsigned int unused_type;

			spec.param_count = 2;
			printk(KERN_INFO "V184_SPI %u %lu %u %d\n", spec.param[1],
			       id, type, domain->ops->translate(domain, &spec, &unused_id, &unused_type));
		}
	}
	of_node_put(node);
	return ret;
}
