/* SPDX-License-Identifier: GPL-2.0-only */
/* Встраивается в miel-usb-clocks. Только поля SCP в окнах владельца. */
#include <linux/iopoll.h>

int miel_scp_clk_split449(unsigned int command);
int miel_scp_clk_split449(unsigned int command)
{
	u32 v, request;
	int ret;

	/* У CONNSYS свой длительный сеанс. Для SCP берём только scp_lock449.
	 * Ожидание внутри probe также заблокировало бы device_shutdown. */
	ACQUIRE(mutex_try, lease)(&scp_lock449);
	ret = ACQUIRE_ERR(mutex_try, &lease);
	if (ret)
		return ret;
	if (!infra_regs || !infra_regs->sspm_layout || miel_blocker(infra_regs))
		return -ENODEV;
	v = readl(infra_regs->top + 0x40);
	if (v == U32_MAX || FIELD_GET(GENMASK(10, 8), v) > 5)
		return -EIO;
	/* clk-mt6781.c, CK_CFG_0[10:8]. Не переключаем живой PLL. */
	if (FIELD_GET(GENMASK(10, 8), v))
		return -EBUSY;
	if (!command)
		return 0;
	if (command != 1 && command != 2)
		return -EINVAL;
	/* AP_AWAKE_LOCK/UNLOCK, исключаем запросы CONNSYS. */
	v = readl(infra_regs->infra + 0xb14);
	if (v)
		return -EBUSY;
	request = 0xa0 | command;
	writel(request, infra_regs->infra + 0xb14);
	ret = readl_poll_timeout(infra_regs->infra + 0xb14, v,
				 v != request, 10, 5000);
	if (v == request || v == 0xa0)
		writel(v, infra_regs->infra + 0xb18);
	return ret ?: (v == 0xa0 ? 0 : -EIO);
}
EXPORT_SYMBOL_GPL(miel_scp_clk_split449);
