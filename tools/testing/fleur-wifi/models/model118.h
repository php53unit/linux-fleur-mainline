/* Буфер вмещает обе операции даже при отказе проверки границы.
 * В режиме 1 учитываем только запрошенный размер, в 2 — расширенный. */
static struct {
	u32 words[0x108/4], mode, size, calls, denied, ends;
	bool bad;
} afe118;

static u8 *map118(u32 base, u32 len)
{
	afe118.bad = base != 0x180b3000 || len != 0x104;
	afe118.size = afe118.mode == 2 ? sizeof(afe118.words) : len;
	return afe118.mode ? (u8 *)afe118.words : NULL;
}

static void write118(u8 *p, u32 value)
{
	size_t off = p - (u8 *)afe118.words;

	afe118.calls++;
	if (off % 4 || off > sizeof(afe118.words)-4) {
		afe118.bad = true;
		return;
	}
	if (off+4 > afe118.size) {
		afe118.denied++;
		return;
	}
	afe118.words[off/4] = value;
}

static void end118(u8 *p)
{
	afe118.ends++;
	if (p != (u8 *)afe118.words)
		afe118.bad = true;
}

#include "extract118.h"

static int run118(void)
{
	u32 m, req, ready, xo, abist;

	for (m = 0; m < 3; m++) {
		memset(&afe118, 0, sizeof(afe118));
		afe118.mode = m;
		consys_afe_reg_setting_mt6781_gen();
		if (afe118.bad)
			return -EIO;
		printk(KERN_INFO "V118_AFE %u %u %u %u %x %x\n", m, afe118.calls,
		       afe118.denied, afe118.ends, afe118.words[12], afe118.words[65]);
	}
	/* Флаги готовности синтетические. Не приравниваем запрос к ответу
	 * и не используем показание одного PLL вместо другого. */
	for (req = 0; req < 4; req++)
		for (ready = 0; ready < 4; ready++)
			for (xo = 0; xo < 2; xo++)
				for (abist = 0; abist < 2; abist++) {
					u32 missing = req & ~ready;
					bool b = ready & CONNINFRA_BUS_CLOCK_BPLL;
					bool w = ready & CONNINFRA_BUS_CLOCK_WPLL;

					printk(KERN_INFO "V118_ROW %u %u %u %u %u %u %u\n",
					       req,ready,xo,abist,missing,b != abist,abist && (!xo || !w));
				}
	return 0;
}
