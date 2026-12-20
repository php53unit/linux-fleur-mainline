#include <linux/completion.h>

static irqreturn_t handler189(int irq, void *cookie)
{
	complete(cookie);
	return IRQ_HANDLED;
}

#include "model190.h"
#include "model191.h"
#include "model193.h"
#include "model194.h"
#include "model196.h"
#include "model197.h"
#include "model198.h"
#include "model200.h"
#include "model201.h"
#include "model202.h"
#include "model203.h"
#include "model214.h"
#include "model215.h"

static int run189(const char *args)
{
	struct irq_fwspec spec = { .param_count = 3, .param = { 0, 255, 4 } };
	struct device_node *node;
	struct irq_domain *domain;
	DECLARE_COMPLETION_ONSTACK(done);
	unsigned int irq, clear;
	int ret = -ENODEV;

	/* Только выделенный запуск virt. Не занимаем уже отображённую линию. */
	if (!strstr(args, " fleur_lab.spi255=1 "))
		return ret;
	node = of_find_compatible_node(NULL, NULL, "arm,gic-v3");
	if (!node)
		return ret;
	spec.fwnode = of_fwnode_handle(node);
	domain = irq_find_matching_fwspec(&spec, DOMAIN_BUS_WIRED);
	if (!domain || irq_find_mapping(domain, 287))
		goto put;
	irq = irq_create_fwspec_mapping(&spec);
	if (!irq)
		goto put;
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, 0, "fleur-spi", &done);
	if (ret)
		goto dispose;
	for (clear = 0; clear < 2; clear++) {
		bool masked, pending, delivered;

		disable_irq(irq);
		ret = -EIO;
		if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) || !masked ||
		    irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true) ||
		    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending) || !pending)
			break;
		if (clear && irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, false))
			break;
		if (irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending))
			break;
		enable_irq(irq);
		delivered = wait_for_completion_timeout(&done, msecs_to_jiffies(100)) != 0;
		printk(KERN_INFO "V189_SPI %u %u %u\n", clear, pending, delivered);
		if (delivered == clear || pending == clear)
			break;
		ret = 0;
	}
	free_irq(irq, &done);
	for (unsigned int mode = 0; !ret && mode < 3; mode++)
		ret = cycle190(irq, mode);
	if (!ret)
		ret = cycle191(irq, false);
	if (!ret)
		ret = cycle191(irq, true);
	for (unsigned int flags = 0; !ret && flags < 4; flags++)
		ret = cycle193(irq, flags);
	if (!ret)
		ret = cycle194(irq, false);
	if (!ret)
		ret = cycle194(irq, true);
	if (!ret)
		ret = cycle196(irq, false);
	if (!ret)
		ret = cycle196(irq, true);
	for (unsigned int mode = 0; !ret && mode < 3; mode++)
		ret = cycle197(irq, mode);
	for (unsigned int mode = 0; !ret && mode < 4; mode++)
		ret = cycle198(irq, mode & 1, mode & 2, false);
	if (!ret)
		ret = cycle198(irq, true, true, true);
	if (!ret)
		ret = run200(irq);
	if (!ret)
		ret = run201(irq);
	if (!ret)
		ret = cycle202(irq, false);
	if (!ret)
		ret = cycle202(irq, true);
	if (!ret)
		ret = run203(irq);
	if (!ret)
		ret = cycle214(irq, false);
	if (!ret)
		ret = cycle214(irq, true);
	for (unsigned int extra = 0; !ret && extra <= 2; extra++)
		ret = cycle215(irq, extra);
	irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, false);
dispose:
	irq_clear_status_flags(irq, IRQ_DISABLE_UNLAZY);
	irq_dispose_mapping(irq);
put:
	of_node_put(node);
	return ret;
}
