/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _LINUX_MIEL_PM_TEST_H
#define _LINUX_MIEL_PM_TEST_H

#include <linux/kconfig.h>

#if defined(CONFIG_ARM64) && defined(CONFIG_ARCH_MEDIATEK) && \
	defined(CONFIG_PM_SLEEP_DEBUG) && defined(CONFIG_SUSPEND) && \
	IS_BUILTIN(CONFIG_PSTORE_RAM) && !defined(CONFIG_PSTORE_CONSOLE)
#define MIEL_PM_MARKERS
#include <linux/types.h>
void miel_rr_mark(const char *step, bool deep, int rc);
void miel_pm_mark(const char *step, int cpu, int rc);
void ramoops_miel_mark(const char *step, int cpu, int rc);
#else
static inline void miel_pm_mark(const char *step, int cpu, int rc) {}
#endif

#endif
