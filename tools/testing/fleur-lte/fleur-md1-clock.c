// SPDX-License-Identifier: GPL-2.0-only
/* Разовая проверка MD_CLOCK_REQUEST на работающем MD1 без доступа к окнам MD. */
#include <linux/arm-smccc.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of_address.h>
#include <mtk_vendor_sip_svc.h>
#include <modem_secure_base.h>

static_assert(MTK_SIP_KERNEL_CCCI_CONTROL == 0xc2000505);
static_assert(MD_CLOCK_REQUEST == 5 && MD_REG_AP_MDSRC_REQ == 0 &&
	      MD_REG_AP_MDSRC_ACK == 1 && MD_REG_AP_MDSRC_SETTLE == 2);

static bool hold;
module_param(hold, bool, 0400);
MODULE_PARM_DESC(hold, "Request MD1 clock for one 3 s sample (default: snapshot only)");

static void __iomem *infra, *spm;

static int clock_smc(unsigned int op, unsigned int value)
{
	struct arm_smccc_res res;

	arm_smccc_smc(MTK_SIP_KERNEL_CCCI_CONTROL, MD_CLOCK_REQUEST,
		      op, value, 0, 0, 0, 0, &res);
	pr_info("fleur-clock: op=%u value=%u result=%d\n", op, value, (s32)res.a0);
	return (s32)res.a0;
}

static u32 sample(const char *phase)
{
	u32 req = readl(spm + 0x430);

	/* В дампе Xiaomi указан 0x434. Сохраняем отдельно от AP_MDSRC_REQ. */
	pr_info("fleur-clock: %s req=%08x off434=%08x r13=%08x src0=%08x en=%08x prot=%08x prot1=%08x\n",
		phase, req, readl(spm + 0x434), readl(spm + 0x110),
		readl(spm + 0x114), readl(infra + 0x220),
		readl(infra + 0x228), readl(infra + 0x258));
	return req;
}

static int clock_probe(void)
{
	u32 req = sample("before");
	int settle, ret = -EIO;

	if (!hold)
		return 0;
	if (req & BIT(0))
		return -EBUSY;
	if (!(readl(spm + 0x16c) & 1) || (readl(spm + 0x300) & 0xd) != 0xd ||
	    (readl(spm + 0x398) & 3) || (readl(infra + 0x94) & BIT(23)))
		return -EAGAIN;
	/*
	 * На Miel даже при a0 == -16 запрос меняет 0x430 с 0 на 0x11.
	 * Как в md_cd_lock_modem_clock_src(), всегда выдаём парный REQ(0).
	 * Окно наблюдения открываем только по фактическим REQ и ACK.
	 */
	clock_smc(MD_REG_AP_MDSRC_REQ, 1);
	settle = clock_smc(MD_REG_AP_MDSRC_SETTLE, 0);
	mdelay(settle > 0 && settle < 10 ? settle : 3);
	clock_smc(MD_REG_AP_MDSRC_ACK, 0);
	req = sample("ack");
	if ((req & (BIT(4) | BIT(0))) != (BIT(4) | BIT(0))) {
		ret = -ETIMEDOUT;
		goto release;
	}
	msleep(3000);
	if ((sample("end") & (BIT(4) | BIT(0))) == (BIT(4) | BIT(0)))
		ret = 0;
release:
	clock_smc(MD_REG_AP_MDSRC_REQ, 0);
	msleep(20);
	if (sample("after") & BIT(0))
		ret = -EBUSY;
	return ret;
}

static int __init fleur_clock_init(void)
{
	struct resource i, s;
	struct device_node *node;
	int ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	node = of_find_compatible_node(NULL, NULL, "mediatek,scpsys");
	if (!node)
		return -ENODEV;
	ret = of_address_to_resource(node, 0, &i);
	if (!ret)
		ret = of_address_to_resource(node, 1, &s);
	of_node_put(node);
	if (ret || i.start != 0x10001000 || s.start != 0x10006000 ||
	    resource_size(&i) < 0x25c || resource_size(&s) < 0x438)
		return -EINVAL;
	infra = ioremap(i.start, 0x25c);
	if (!infra)
		return -ENOMEM;
	spm = ioremap(s.start, 0x438);
	if (!spm) {
		iounmap(infra);
		return -ENOMEM;
	}
	ret = clock_probe();
	iounmap(spm);
	iounmap(infra);
	return ret;
}

static void __exit fleur_clock_exit(void) {}
module_init(fleur_clock_init);
module_exit(fleur_clock_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur MD1 bounded CCCI clock diagnostic");
