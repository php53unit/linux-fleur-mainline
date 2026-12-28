// SPDX-License-Identifier: GPL-2.0-only
/* Завершение CPU_OFF на управляющем ядре MT6781, как в Xiaomi cpuhp. */
#define pr_fmt(fmt) "miel-cpuhp: " fmt

#include <linux/cpu.h>
#include <linux/cpuhotplug.h>
#include <linux/of.h>
#include <linux/psci.h>
#include <linux/topology.h>
#include <uapi/linux/psci.h>

#include "miel-cpuhp.h"

static cpumask_t started;
static bool failed;

static bool miel_is_off(unsigned int cpu)
{
	return psci_ops.affinity_info(cpu_logical_map(cpu), 0) ==
		PSCI_0_2_AFFINITY_LEVEL_OFF;
}

static long miel_smc(unsigned int id, unsigned int target)
{
	struct arm_smccc_res res;

	arm_smccc_smc(id, target, 0, 0, 0, 0, 0, 0, &res);
	pr_info("down CPU%u status=%ld\n", target, (long)res.a0);
	return res.a0;
}

static int miel_online(unsigned int cpu)
{
	cpumask_set_cpu(cpu, &started);
	return 0;
}

static int miel_dead(unsigned int cpu)
{
	long ret;

	/* Откат неудачного CPU_ON тоже проходит через BP_PREPARE. */
	if (!cpumask_test_and_clear_cpu(cpu, &started) || failed)
		return 0;

	ret = miel_power_down(cpu, *cpumask_bits(cpu_online_mask), miel_is_off, miel_smc);
	if (ret) {
		/* Стадия необратима. Повторные SiP после ошибки запрещены. */
		failed = true;
		pr_err("CPU%u down failed (%ld), disabling SiP callbacks\n", cpu, ret);
	}
	return 0;
}

static bool __init miel_topology_valid(void)
{
	unsigned int cpu;

	if (nr_cpu_ids != 8 || num_online_cpus() != 8)
		return false;

	/* После remove_cpu_topology() маска кластера уже неполная. */
	for_each_online_cpu(cpu) {
		if (!miel_cpu_layout(cpu, cpu_logical_map(cpu), topology_cluster_id(cpu),
				     *cpumask_bits(topology_cluster_cpumask(cpu))))
			return false;
	}
	return true;
}

static int __init miel_cpuhp_init(void)
{
	struct device_node *node;
	int state, ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return 0;

	node = of_find_node_by_path("/psci");
	if (!node)
		return -ENODEV;
	ret = of_property_match_string(node, "method", "smc");
	of_node_put(node);
	if (ret != 0 || !psci_ops.affinity_info || !psci_ops.cpu_off || !psci_ops.cpu_on)
		return -ENODEV;

	cpus_read_lock();
	if (!miel_topology_valid()) {
		pr_err("unexpected CPU topology\n");
		ret = -EINVAL;
		goto unlock;
	}

	state = cpuhp_setup_state_cpuslocked(CPUHP_AP_ONLINE_DYN, "soc/miel:online",
					    miel_online, NULL);
	if (state < 0) {
		ret = state;
		goto unlock;
	}

	ret = cpuhp_setup_state_nocalls_cpuslocked(CPUHP_BP_PREPARE_DYN, "soc/miel:dead",
						  NULL, miel_dead);
	if (ret < 0)
		cpuhp_remove_state_nocalls_cpuslocked(state);
	else
		pr_info("MT6781 CPU0-5 / CPU6-7 ready\n");
unlock:
	cpus_read_unlock();
	return ret < 0 ? ret : 0;
}
late_initcall(miel_cpuhp_init);
