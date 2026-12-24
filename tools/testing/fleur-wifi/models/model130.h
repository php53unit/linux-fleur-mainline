static u32 reason130, requests130, callbacks130;
static bool pending130;

static void worker130(struct work_struct *work)
{
	/* Здесь заканчивается модель. Вызов WMT заменён счётчиком. */
	callbacks130++;
}
static DECLARE_WORK(job130, worker130);

static void request130(void)
{
	requests130++;
	pending130 = schedule_work(&job130);
}

#include "extract130.h"

static int run130(void)
{
	static const u32 words[] = {0x6781, 0xdead0001, 0xffffffff, 0xdeadfeed};
	u32 i, chip, flags;

	for (i = 0; i < ARRAY_SIZE(words); i++)
		for (chip = 0; chip < 4; chip++)
			for (flags = 0; flags < 8; flags++) {
				bool ok;

				reads129 = reason130 = requests130 = callbacks130 = 0;
				pending130 = false;
				ok = read130(words[i], chip != 0, words[chip], flags);
				/* До следующего сценария и выгрузки дожидаемся работы. */
				flush_work(&job130);
				printk(KERN_INFO "V130_ROW %x %u %u %u %u %u %u %u %u\n",
				       words[i], chip, flags, ok, reads129, reason130,
				       requests130, pending130, callbacks130);
			}
	/* Политика стенда: снятия флага недостаточно. Значение контрольного
	 * слова задаёт модель, физического чтения после сброса нет. */
	for (i = 0; i < 4; i++)
		for (chip = 0; chip < ARRAY_SIZE(words); chip++) {
			bool started = i != 0, finished = i >= 2;
			bool resetting = started && !finished;
			bool admit = finished && i == 3 && words[chip] == 0x6781;

			printk(KERN_INFO "V130_END %u %x %u %u\n",
			       i, words[chip], resetting, admit);
		}
	return 0;
}
