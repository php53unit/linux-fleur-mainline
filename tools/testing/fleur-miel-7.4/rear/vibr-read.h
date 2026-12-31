/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/delay.h>
#include <linux/mfd/mt6358/registers.h>
#include "view.h"

#define VCM_EN MT6358_LDO_VIBR_CON0
#define VCM_QI MT6358_LDO_VIBR_CON1
#define VCM_ANA MT6358_VIBR_ANA_CON0
#define VCM_OP 0x1d0a
#define VCM_OC 0x1a6e
#define VCM_IRQ 0x1a6a
#define VCM_IRQ_EN 0x1a56
/* MT6358_LDO_TOP_INT_MASK_CON1, только чтение. */
#define VCM_IRQ_MASK 0x1a62
/* MT6781, upmu_hw.h. Не читаем порты SET/CLR. */
#define VCM_OP_CFG 0x1d10
#define VCM_CLK 0x1a4a
#define VCM_AUX 0x1e46
#define VCM_TRIM 0x1e70

struct lens_io {
	struct miel_view view;
	typeof(&miel_pwrap_view_begin) begin;
	bool owned;
	void __iomem *base;
};

/* WACS2 только под общей блокировкой загруженного владельца MT6366.
 * Весь обмен синхронный, без ожидания датчика под блокировкой. */
static int lens_acquire(struct lens_io *p, bool quick)
{
	int ret, i;
	typeof(&miel_pwrap_view_begin) begin;

	p->base = ioremap(0x1000d000, SZ_4K);
	if (!p->base)
		return -ENOMEM;
	begin = symbol_get(miel_pwrap_view_begin);
	if (!begin) {
		iounmap(p->base);
		return -ENODEV;
	}
	p->begin = begin;
	for (i = 0; i < 80; i++) {
		ret = begin(&p->view);
		if (ret != -EBUSY || quick)
			break;
		usleep_range(1000, 1300);
	}
	if (ret) {
		symbol_put(miel_pwrap_view_begin);
		iounmap(p->base);
	}
	p->owned = !ret;
	return ret;
}
static int lens_begin(struct lens_io *p)
{
	return lens_acquire(p, false);
}
static void lens_end(struct lens_io *p)
{
	if (p->owned)
		p->view.end(&p->view);
	symbol_put(miel_pwrap_view_begin);
	iounmap(p->base);
}
static int lens_wait(struct lens_io *p, u32 state, u32 *word)
{
	u32 v;
	int ret = readl_poll_timeout_atomic(p->base + 0xc24, v,
					   ((v >> 16) & 7) == state, 1, 5000);
	if (ret || v == U32_MAX || !(v & BIT(22)))
		return -EIO;
	*word = v & 0xffff;
	return 0;
}
static int lens_read(struct lens_io *p, u16 reg, u32 *word)
{
	u32 idle;
	int ret;
	if (reg != VCM_EN && reg != VCM_QI && reg != VCM_ANA &&
	    reg != VCM_OP && reg != VCM_OC && reg != VCM_IRQ &&
	    reg != VCM_IRQ_EN && reg != VCM_IRQ_MASK &&
	    reg != MT6358_LDO_VIBR_CON2 && reg != MT6358_LDO_VIBR_CON3 &&
	    reg != VCM_OP_CFG && reg != VCM_CLK && reg != VCM_AUX &&
	    reg != VCM_TRIM)
		return -EINVAL;
	ret = p->view.valid(&p->view);
	if (ret)
		return ret;
	/* Только запрос чтения, бит 31 обязательно нулевой.
	 * 0xc28 подтверждает собственный ответ WACS2, не IRQ PMIC. */
	writel((u32)reg << 15, p->base + 0xc20);
	ret = lens_wait(p, 6, word);
	if (ret)
		return ret;
	writel(1, p->base + 0xc28);
	return lens_wait(p, 0, &idle);
}
static int lens_state(struct lens_io *p, u32 *en, u32 *ana, u32 *qi)
{
	return lens_read(p, VCM_EN, en) ?: lens_read(p, VCM_ANA, ana) ?:
	       lens_read(p, VCM_QI, qi);
}
