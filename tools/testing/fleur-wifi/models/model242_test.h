static int run242(void)
{
	struct device_node other = { .full_name = "chosen" };
	struct of_phandle_args a = { .np = of_chosen, .args_count = 1, .args = { 2 } };
	unsigned int i;

	/* Проверяем также повторный вход после отказов, не открывая Mailbox. */
	for (i = 0; i < 7; i++) {
		const char *path = i == 5 ? "/sspm@10400000" : "/chosen";

		a.np = i == 1 ? &other : of_chosen;
		a.args_count = i == 2 ? 0 : i == 3 ? 2 : 1;
		a.args[0] = i == 4 ? 1 : 2;
		printk(KERN_INFO "V242_ROUTE %u %u\n", i, miel_route242(&a, path));
	}
	return 0;
}
