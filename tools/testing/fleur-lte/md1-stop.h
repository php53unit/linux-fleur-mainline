// SPDX-License-Identifier: GPL-2.0
#ifndef MIEL_MD1_STOP_H
#define MIEL_MD1_STOP_H

#include <linux/io.h>

#define MD1_SPM_PWR_STATUS 0x16c
#define MD1_SPM_PWR_CON 0x300
#define MD1_SPM_BUCK_ISO 0x398
#define MD1_INFRA_PROT_STA 0x228
#define MD1_INFRA_PROT_STA1 0x258
#define MD1_BUS_PROT (BIT(7) | BIT(3) | BIT(4))
#define MD1_BUS_PROT1 BIT(6)

struct md1_stop_status {
	u32 power;
	u32 control;
	u32 isolation;
	u32 bus;
	u32 bus1;
};

static inline bool md1_stopped(const struct md1_stop_status *status)
{
	return !(status->power & BIT(0)) &&
		!(status->control & (BIT(2) | BIT(0))) &&
		(status->isolation & 3) == 3 &&
		(status->bus & MD1_BUS_PROT) == MD1_BUS_PROT &&
		(status->bus1 & MD1_BUS_PROT1) == MD1_BUS_PROT1;
}

static inline void md1_read_stop_status(void __iomem *spm, void __iomem *infra,
					struct md1_stop_status *status)
{
	status->power = readl(spm + MD1_SPM_PWR_STATUS);
	status->control = readl(spm + MD1_SPM_PWR_CON);
	status->isolation = readl(spm + MD1_SPM_BUCK_ISO);
	status->bus = readl(infra + MD1_INFRA_PROT_STA);
	status->bus1 = readl(infra + MD1_INFRA_PROT_STA1);
}
#endif
