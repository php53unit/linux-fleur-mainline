// SPDX-License-Identifier: GPL-2.0-only
/* Пассивная проверка состояния MD1 на MT6781. Регистры не изменяются. */
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>

static int __init fleur_md1_status_init(void)
{
	struct device_node *node;
	struct resource infra_res, spm_res, ccif_res;
	void __iomem *infra, *spm, *ccif;
	u32 pwr, prot, prot1, infra1;
	int ret;

	if (!of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;

	node = of_find_compatible_node(NULL, NULL, "mediatek,scpsys");
	if (!node)
		return -ENODEV;
	ret = of_address_to_resource(node, 0, &infra_res);
	if (!ret)
		ret = of_address_to_resource(node, 1, &spm_res);
	of_node_put(node);
	if (ret || infra_res.start != 0x10001000 ||
	    spm_res.start != 0x10006000 ||
	    resource_size(&infra_res) < 0x25c ||
	    resource_size(&spm_res) < 0x39c)
		return -EINVAL;

	infra = ioremap(infra_res.start, resource_size(&infra_res));
	if (!infra)
		return -ENOMEM;
	spm = ioremap(spm_res.start, resource_size(&spm_res));
	if (!spm) {
		iounmap(infra);
		return -ENOMEM;
	}

	/* Смещения сверены с clk-mt6781-pg.c в штатном ядре Xiaomi. */
	pr_info("fleur-md1-status: pwr=%08x pwr2=%08x ctrl=%08x iso=%08x prot=%08x prot1=%08x\n",
		readl(spm + 0x16c), readl(spm + 0x170),
		readl(spm + 0x300), readl(spm + 0x398),
		readl(infra + 0x228), readl(infra + 0x258));
	/* Статусы gate относятся к INFRA_AO, чтение не включает часы. */
	infra1 = readl(infra + 0x94);
	pr_info("fleur-md1-status: infra1=%08x infra3=%08x\n",
		infra1, readl(infra + 0xc8));
	pwr = readl(spm + 0x16c);
	prot = readl(infra + 0x228);
	prot1 = readl(infra + 0x258);
	/* AP CCIF читаем только при включённом домене и открытой шине. */
	if ((pwr & BIT(0)) && !(prot & (BIT(7) | BIT(3) | BIT(4))) &&
	    !(prot1 & BIT(6)) && !(infra1 & BIT(23))) {
		node = of_find_compatible_node(NULL, NULL, "mediatek,mddriver");
		if (node) {
			ret = of_address_to_resource(node, 0, &ccif_res);
			of_node_put(node);
			if (!ret && ccif_res.start == 0x10209000 &&
			    resource_size(&ccif_res) >= 0x18) {
				ccif = ioremap(ccif_res.start, resource_size(&ccif_res));
				if (ccif) {
					pr_info("fleur-md1-status: ccif_con=%08x busy=%08x rchnum=%08x\n",
						readl(ccif), readl(ccif + 0x04), readl(ccif + 0x10));
					iounmap(ccif);
				}
			}
		}
	}
	iounmap(spm);
	iounmap(infra);
	return 0;
}

static void __exit fleur_md1_status_exit(void) {}

module_init(fleur_md1_status_init);
module_exit(fleur_md1_status_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur MT6781 passive MD1 power status");
