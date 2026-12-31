/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __MIEL_CPUHP_H
#define __MIEL_CPUHP_H

/* Xiaomi fleur, MT6781, SMC64. Аргументы SiP — номера Linux, а не MPIDR. */
#define MIEL_DOWN_CORE		0xc2000212U

static inline bool miel_cpu_layout(unsigned int cpu, unsigned long mpidr,
				   int cluster, unsigned long siblings)
{
	if (cpu >= 8 || mpidr != (cpu << 8))
		return false;
	if (cpu < 6)
		return cluster == 0 && siblings == 0x3f;

	return cluster == 1 && siblings == 0xc0;
}

static inline long miel_power_down(unsigned int cpu, unsigned long online,
				   bool (*is_off)(unsigned int),
				   long (*send)(unsigned int, unsigned int))
{
	/* CPU0 остаётся в сети при pm_test. */
	if (!cpu || cpu >= 8 || !(online & 1) || (online & (1UL << cpu)) ||
	    (online & ~0xffUL) || !is_off(cpu))
		return -EBUSY;

	/* На Miel POWER_DOWN_CLUSTER возвращает SIP_SVC_E_NOT_SUPPORTED. */
	return send(MIEL_DOWN_CORE, cpu);
}

#endif
