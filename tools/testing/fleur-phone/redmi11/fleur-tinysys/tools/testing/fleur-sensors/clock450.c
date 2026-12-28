// SPDX-License-Identifier: GPL-2.0-only
/* В QEMU используем те же проверки, что в поставщике USB, на трёх
 * страницах обычной памяти. Ни один адрес телефона не отображается. */
#include <linux/bitfield.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/slab.h>
#include "kernel/clk/usb-health.h"

static u32 infra_word(struct miel_usb_regs *regs, u16 off)
{
	return readl(regs->infra + off);
}

#include "kernel/clk/infra-view.h"
#include "kernel/clk/clk449.inc"

static int check_split(struct miel_usb_regs *regs)
{
	struct miel_view wifi, second;
	int rc = -EINVAL;

	if (miel_infra_view_begin(&wifi))
		return -EIO;
	if (miel_scp_clk_split449(0) || miel_infra_view_begin(&second) != -EBUSY)
		goto done;
	scoped_guard(mutex, &scp_lock449) {
		if (miel_scp_clk_split449(0) != -EBUSY || wifi.valid(&wifi))
			goto done;
	}
	/* Занятое поле CONNSYS нельзя сбрасывать при запросе AP. */
	writel(0xa4, regs->infra + 0xb14);
	if (miel_scp_clk_split449(1) != -EBUSY ||
	    readl(regs->infra + 0xb14) != 0xa4 || readl(regs->infra + 0xb18))
		goto done;
	writel(0, regs->infra + 0xb14);
	writel(BIT(8), regs->top + 0x40);
	if (miel_scp_clk_split449(0) != -EBUSY)
		goto done;
	writel(0, regs->top + 0x40);
	if (miel_scp_clk_split449(1) != -ETIMEDOUT ||
	    readl(regs->infra + 0xb18) != 0xa1 || wifi.valid(&wifi))
		goto done;
	writel(0, regs->infra + 0xb14);
	if (miel_scp_clk_split449(2) != -ETIMEDOUT ||
	    readl(regs->infra + 0xb18) != 0xa2 || wifi.valid(&wifi))
		goto done;
	rc = 0;
done:
	wifi.end(&wifi);
	return rc;
}

static int __init clock_test(void)
{
	struct miel_usb_regs regs = { .sspm_layout = true };
	u8 *memory __free(kfree) = NULL;
	int rc;

	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	memory = kzalloc(3 * SZ_4K, GFP_KERNEL);
	if (!memory)
		return -ENOMEM;
	regs.top = (void __iomem *)memory;
	regs.pll = regs.top + SZ_4K;
	regs.infra = regs.pll + SZ_4K;
	writel(1, regs.pll + UNIVPLL_PWR);
	writel(BIT(24) | BIT(0), regs.pll + UNIVPLL_CON0);
	writel(1, regs.pll + UNIVPLL_CON1);
	writel(2, regs.top + CLK_CFG_6);
	infra_online(&regs);
	rc = check_split(&regs);
	infra_offline(&regs);
	if (rc || miel_scp_clk_split449(0) != -ENODEV)
		return -EIO;
	pr_info("TINY449_SPLIT_OK wifi=held scp=independent busy=refused timeout=bounded offline=refused\n");
	return 0;
}
module_init(clock_test);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU only: simultaneous CONNSYS and TinySys register access");
