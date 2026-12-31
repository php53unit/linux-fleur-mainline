#include <linux/completion.h>

static int run222(void)
{
	unsigned int i;

	for (i = 0; i < 5; i++) {
		DECLARE_COMPLETION_ONSTACK(oid);
		bool first, second, a, b;

		/* Фиксируем порядок двух проверок без зависимости от планировщика. */
		a = !completion_done(&oid);
		if ((i == 0 || i == 2) && a)
			complete(&oid);
		if (i == 2)
			first = try_wait_for_completion(&oid);
		b = !completion_done(&oid);
		if (i != 0 && i != 2 && a)
			complete(&oid);
		if (i != 2)
			first = try_wait_for_completion(&oid);

		/* Сравниваем очистку до и после последнего сигнала. */
		if (i == 3)
			reinit_completion(&oid);
		if (b)
			complete(&oid);
		if (i == 4)
			reinit_completion(&oid);
		second = try_wait_for_completion(&oid);
		printk(KERN_INFO "V222_OID %u %u %u %u\n", i, b, first, second);
	}
	return 0;
}
