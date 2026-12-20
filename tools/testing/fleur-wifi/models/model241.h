#include <linux/of.h>

/* Сравниваем сам узел, чтобы не принять одноимённый объект другой ветви. */
static bool same241(struct device_node *np, const char *path)
{
	struct device_node *expected = of_find_node_by_path(path);
	bool ok = expected && expected == np && of_device_is_available(np);

	of_node_put(expected);
	return ok;
}

static int run241(void)
{
	struct device_node other = { .full_name = "chosen" };
	struct device_node pmic = { .full_name = "sspm@10400000" };

	/* /chosen получен при реальной распаковке дерева virt. Контроллер
	 * SSPM не создаём и не запрашиваем канал Mailbox. */
	printk(KERN_INFO "V241_OF %s %u %u %u %u %u\n",
	       of_node_full_name(of_chosen),
	       !strcmp(of_node_full_name(of_chosen), "/chosen"),
	       same241(of_chosen, "/chosen"), same241(&other, "/chosen"),
	       same241(of_chosen, "/sspm@10400000"),
	       !strcmp(of_node_full_name(&pmic), "/sspm@10400000"));
	return 0;
}
