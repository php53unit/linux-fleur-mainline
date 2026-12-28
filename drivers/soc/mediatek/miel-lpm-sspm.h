/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _MIEL_LPM_SSPM_H
#define _MIEL_LPM_SSPM_H

#include <linux/delay.h>
#include <linux/io.h>
#include <linux/miel-lpm.h>
#include "miel-lpm-flow.h"

/* IPIS_C_SPM_SUSPEND, MBOX1[10..17] -> MBOX2[30]. */
#define MIEL_MCDI_TX	10
#define MIEL_MCDI_RX	30

static inline bool miel_lease(const struct miel_lpm_port *port)
{
	return port->valid() &&
	       (port->wake() & MIEL_WAKE_REQUIRED) == MIEL_WAKE_REQUIRED;
}

static inline bool miel_empty(const struct miel_lpm_port *p)
{
	return !(readl(p->set) & BIT(MIEL_MCDI_TX)) &&
	       !(readl(p->clr) & BIT(MIEL_MCDI_RX));
}

/* Единственная разрешённая команда. При неясном исходе исключаем повтор:
 * запоздалый ответ не имеет номера и неотличим от ответа следующего обмена.
 */
static inline int miel_mcdi_get(struct miel_lpm_port *p)
{
	const u32 msg[8] = { MIEL_GET_MCDI };
	const u32 bit = BIT(MIEL_MCDI_RX);
	ktime_t limit;
	u32 offset;
	int i;

	if (p->uncertain || !p->valid || !p->wake || IS_ERR_OR_NULL(p->base) ||
	    IS_ERR_OR_NULL(p->tx) || IS_ERR_OR_NULL(p->rx) ||
	    IS_ERR_OR_NULL(p->set) || IS_ERR_OR_NULL(p->clr) || !miel_lease(p))
		return -EACCES;
	if (!miel_empty(p))
		return -EBUSY;
	for (i = 0; i < ARRAY_SIZE(msg); i++) {
		if (!miel_lease(p))
			return -ESTALE;
		writel(msg[i], p->tx + MIEL_MCDI_TX + i);
	}
	if (!miel_lease(p) || !miel_empty(p))
		return -ESTALE;
	limit = ktime_add_ms(ktime_get(), 2000);
	p->uncertain = true;
	writel(BIT(MIEL_MCDI_TX), p->set);
#ifdef MIEL_LPM_TEST_PEER
	miel_test_reply(p);
#endif
	for (;;) {
		if (!miel_lease(p))
			return -ESTALE;
		if (ktime_compare(ktime_get(), limit) >= 0)
			return -ETIMEDOUT;
		if (readl(p->clr) & bit)
			break;
		usleep_range(200, 400);
	}
	if (readl(p->set) & BIT(MIEL_MCDI_TX))
		return -EPROTO;
	offset = readl(p->rx + MIEL_MCDI_RX);
	if (!miel_lease(p) || !(readl(p->clr) & bit) ||
	    readl(p->rx + MIEL_MCDI_RX) != offset ||
	    ktime_compare(ktime_get(), limit) >= 0)
		return -ESTALE;
	/* На плате W1C. Не подтверждаем чужие события, включая PMIC. */
#ifdef MIEL_LPM_TEST_PEER
	writel(readl(p->clr) & ~bit, p->clr);
#else
	writel(bit, p->clr);
#endif
	if (!miel_lease(p) || !miel_empty(p))
		return -ESTALE;
	if (!miel_sbuf_valid(offset))
		return -ERANGE;
	p->uncertain = false;
	p->mcdi = p->base + offset;
	return 0;
}

static inline bool miel_ready(struct miel_lpm_port *p)
{
	u32 __iomem *m = p->mcdi;
	u32 sta, ap, ctrl, buck, pll;

	if (!m || p->uncertain || !miel_lease(p))
		return false;
	sta = readl(m + 8);
	ap = readl(m);
	ctrl = readl(m + 4);
	buck = readl(m + 6);
	pll = readl(m + 7);
	return miel_mcdi_ready(ap, ctrl, buck, pll, sta, readl(m + 8));
}

/* После удачного захвата все выходы парные, включая отказ перед noirq. */
static inline int miel_mcdi_acquire(const struct miel_lpm_owner *owner,
				    struct miel_lpm_port *p, bool *acquired)
{
	int ret;

	*p = (struct miel_lpm_port){};
	ret = owner->acquire(MIEL_IPI_SPM, p);
	if (ret)
		return ret;
	*acquired = true;
	ret = miel_mcdi_get(p);
	if (ret)
		return ret;
	return miel_ready(p) ? 0 : -EAGAIN;
}

static inline void miel_mcdi_release(const struct miel_lpm_owner *owner,
				      struct miel_lpm_port *p, bool *acquired, bool *poisoned)
{
	if (!*acquired)
		return;
	*poisoned |= p->uncertain;
	owner->release(p->uncertain);
	*acquired = false;
	*p = (struct miel_lpm_port){};
}

#endif
