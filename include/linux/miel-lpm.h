/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _LINUX_MIEL_LPM_H
#define _LINUX_MIEL_LPM_H

#include <linux/kconfig.h>
#include <linux/types.h>

struct device;

#if defined(CONFIG_ARM64) && defined(CONFIG_ARCH_MEDIATEK) && \
	defined(CONFIG_PM_SLEEP_DEBUG) && defined(CONFIG_SUSPEND) && \
	defined(CONFIG_ARM_PSCI_CPUIDLE) && defined(CONFIG_CPU_PM) && \
	defined(CONFIG_SERIAL_8250_CONSOLE) && \
	IS_BUILTIN(CONFIG_SERIAL_8250_MT6577) && IS_BUILTIN(CONFIG_CRC32)
#define MIEL_LPM

#define MIEL_WAKE_POWER	(1U << 0)
#define MIEL_WAKE_RTC	(1U << 1)
#define MIEL_WAKE_EINT	(1U << 2)
#define MIEL_WAKE_CIRQ	(1U << 3)
#define MIEL_WAKE_REQUIRED	(MIEL_WAKE_POWER | MIEL_WAKE_RTC | MIEL_WAKE_EINT | MIEL_WAKE_CIRQ)

struct miel_lpm_port {
	void __iomem *base;
	u32 __iomem *tx, *rx, *set, *clr;
	bool (*valid)(void);
	u32 (*wake)(void);
	bool uncertain;
	u32 __iomem *mcdi;
};

/*
 * Контроллер удерживает ресурс, питание и исключительное право на
 * очищенный канал до release. valid и wake не спят, в том числе в noirq.
 */
struct miel_lpm_owner {
	struct device *dev;
	int (*acquire)(unsigned int channel, struct miel_lpm_port *port);
	void (*release)(bool uncertain);
};

int miel_lpm_attach(const struct miel_lpm_owner *owner);
void miel_lpm_detach(const struct miel_lpm_owner *owner);
bool miel_psci_power_down(u32 state);
bool miel_lpm_idle(void);
int miel_lpm_result(void);
bool miel_lpm_uart_enabled(void);
int miel_lpm_tx(const u8 *buf, size_t len);
void miel_lpm_psci(const char *step, int rc);
#else
static inline bool miel_lpm_idle(void) { return false; }
static inline int miel_lpm_result(void) { return 0; }
static inline void miel_lpm_psci(const char *step, int rc) {}
#endif

#endif
