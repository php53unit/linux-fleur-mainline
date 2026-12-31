// SPDX-License-Identifier: GPL-2.0-only
/* Пассивная проверка признака BROM из md_start_platform() Xiaomi. */
#include <linux/io.h>
#include <linux/miel-pwrap-md1.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>

/* Снимок читает PMIC через штатный сериализованный интерфейс PWRAP. */
static void fleur_md1_log_pmic(void)
{
	typeof(&miel_pwrap_md1_rail411_snapshot) snapshot;
	struct miel_md1_rail411 rail;
	int ret;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return;
	snapshot = symbol_get(miel_pwrap_md1_rail411_snapshot);
	if (!snapshot) {
		pr_info("fleur-md1-boot: PMIC snapshot unavailable\n");
		return;
	}
	ret = snapshot(&rail);
	symbol_put(miel_pwrap_md1_rail411_snapshot);
	if (ret)
		pr_info("fleur-md1-boot: PMIC snapshot error=%d\n", ret);
	else
		pr_info("fleur-md1-boot: vmodem=%x/%x vsram_core=%x vsram_others=%x\n",
			rail.vmodem_set, rail.vmodem_actual,
			rail.vsram_core, rail.vsram_others);
}

static int __init fleur_md1_boot_status_init(void)
{
	struct device_node *node;
	struct resource infra_res, spm_res, boot_res;
	void __iomem *infra, *spm, *boot, *release;
	u32 pwr, ctrl, iso, prot, prot1, gate, status[4];
	int ret, i;

	if (!of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	fleur_md1_log_pmic();
	node = of_find_compatible_node(NULL, NULL, "mediatek,scpsys");
	if (!node)
		return -ENODEV;
	ret = of_address_to_resource(node, 0, &infra_res);
	if (!ret)
		ret = of_address_to_resource(node, 1, &spm_res);
	of_node_put(node);
	if (ret || infra_res.start != 0x10001000 ||
	    spm_res.start != 0x10006000 ||
	    resource_size(&infra_res) < 0x260 ||
	    resource_size(&spm_res) < 0x39c)
		return -EINVAL;

	infra = ioremap(infra_res.start, resource_size(&infra_res));
	spm = ioremap(spm_res.start, resource_size(&spm_res));
	if (!infra || !spm) {
		ret = -ENOMEM;
		goto unmap;
	}
	pwr = readl(spm + 0x16c);
	ctrl = readl(spm + 0x300);
	iso = readl(spm + 0x398);
	prot = readl(infra + 0x228);
	prot1 = readl(infra + 0x258);
	gate = readl(infra + 0x94);
	pr_info("fleur-md1-boot: pwr=%08x ctl=%08x iso=%08x prot0=%08x prot1=%08x gate=%08x\n",
		pwr, ctrl, iso, prot, prot1, gate);
	/* Не обращаемся к окну BROM при отключённом домене или защите шины. */
	if (!(pwr & 1) || (ctrl & 0xd) != 0xd ||
	    (prot & (BIT(7) | BIT(4) | BIT(3))) ||
	    (prot1 & BIT(6)) || (gate & BIT(23))) {
		pr_info("fleur-md1-boot: domain not accessible\n");
		ret = -EAGAIN;
		goto unmap;
	}
	node = of_find_compatible_node(NULL, NULL, "mediatek,security_ao");
	if (!node) {
		ret = -ENODEV;
		goto unmap;
	}
	ret = of_address_to_resource(node, 0, &boot_res);
	of_node_put(node);
	if (ret || boot_res.start != 0x1001a000 ||
	    resource_size(&boot_res) < 0x834) {
		ret = -EINVAL;
		goto unmap;
	}
	boot = ioremap(boot_res.start, resource_size(&boot_res));
	if (!boot) {
		ret = -ENOMEM;
		goto unmap;
	}
	for (i = 0; i < ARRAY_SIZE(status); i++)
		status[i] = readl(boot + 0x824 + i * 4);
	pr_info("fleur-md1-boot: brom_pass=%d status=%08x/%08x/%08x/%08x\n",
		status[0] == 1 && status[1] == 1 &&
		status[2] == 1 && status[3] == 1,
		status[0], status[1], status[2], status[3]);
	iounmap(boot);
	/* Xiaomi читает MD_BOOT_VECTOR_EN после записи в md_cd_let_md_go(). */
	release = ioremap(0x20000024, sizeof(u32));
	if (!release) {
		ret = -ENOMEM;
		goto unmap;
	}
	pr_info("fleur-md1-boot: boot_release=%u\n", readl(release) & 1);
	iounmap(release);
	ret = 0;
unmap:
	if (spm)
		iounmap(spm);
	if (infra)
		iounmap(infra);
	return ret;
}

static void __exit fleur_md1_boot_status_exit(void) {}
module_init(fleur_md1_boot_status_init);
module_exit(fleur_md1_boot_status_exit);
MODULE_LICENSE("GPL");
