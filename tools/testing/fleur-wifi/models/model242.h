/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/of.h>

/* full_name может содержать только имя. Проверяем объект по точному пути. */
static inline bool miel_route242(const struct of_phandle_args *a, const char *path)
{
	struct device_node *expected;
	bool ok;

	if (a->args_count != 1 || a->args[0] != 2)
		return false;
	expected = of_find_node_by_path(path);
	ok = expected && expected == a->np && of_device_is_available(expected);
	of_node_put(expected);
	return ok;
}
