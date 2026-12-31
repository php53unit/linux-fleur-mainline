struct ring141 {
	u32 hw_desc_base, hw_desc_base_ext, hw_cidx_addr, hw_didx_addr;
	u32 hw_cnt_addr, RxCpuIdx, u4RingSize;
};
struct bank141 {
	u32 values[5], writes;
	bool unexpected;
};

static void write141(struct bank141 *b, u32 addr, u32 val)
{
	/* Любая запись вне RX1 или вне ожидаемого порядка проваливает тест. */
	const u32 order[] = {0x4410, 0x4418, 0x4414, 0x4584};

	if (b->writes >= ARRAY_SIZE(order) || addr != order[b->writes]) {
		b->unexpected = true;
		return;
	}
	b->values[b->writes++] = val;
}
#include "extract141.h"

/* Ответы имитируются на стороне регистра. Сбой шины оставляет
 * выходное слово нетронутым, даже если оно совпадало с ожидаемым.
 */
static int read141(struct bank141 *b, u32 index, u32 fault, u32 *value)
{
	if (fault == index + 6)
		return -EIO;
	*value = b->values[index];
	if (fault == index + 1)
		*value ^= 1;
	if (!index && fault == 11)
		*value = 0xffffffff;
	if (!index && fault == 12)
		*value = 0xdeadfeed;
	return 0;
}

static int stage141(struct rx140 *live, u64 pool, u32 gates, u32 fault, struct bank141 *b)
{
	struct rx140 trial = *live;
	u64 addr;
	u32 expected[5], i;
	int rc;

	/* Физическое смещение складываем только после проверки всего пула. */
	if (pool > BIT_ULL(36) - 0x600000)
		return -ERANGE;
	rc = switch140(&trial, 1, gates, 0);
	if (rc)
		return rc;
	addr = pool + trial.base;
	live->held = trial.held;
	live->blocked = true;
	program141(b, 1, addr);
	if (b->unexpected || b->writes != 4)
		return -EINVAL;

	/* Нулевой DIDX — условие стенда после сброса, его не записываем. */
	expected[0] = lower_32_bits(addr);
	expected[1] = trial.cpu;
	expected[2] = trial.count;
	expected[3] = upper_32_bits(addr);
	expected[4] = 0;
	for (i = 0; i < ARRAY_SIZE(expected); i++) {
		u32 value = expected[i];

		rc = read141(b, i, fault, &value);
		if (rc || value != expected[i])
			return -EIO;
	}
	*live = trial;
	return 0;
}

static int run141(void)
{
	union WPDMA_RST_IDX_STRUCT mask = {};
	u64 pools[] = {0x50000000ULL, 0x150000000ULL, BIT_ULL(36) - 0x600000, BIT_ULL(36)};
	u32 i, fault, gates;

	mask.field.RST_DRX_IDX1 = 1;
	printk(KERN_INFO "V141_MASK %x\n", mask.word);
	for (i = 0; i < 16; i++)
		printk(KERN_INFO "V141_DMA %x %x\n", i, disable141(i));
	for (i = 0; i < ARRAY_SIZE(pools); i++)
		for (fault = 0; fault <= 12; fault++)
			for (gates = 14; gates <= 15; gates++) {
				struct rx140 live = {.held = 1};
				struct bank141 bank = {};
				int rc = stage141(&live, pools[i], gates, fault, &bank);

				if (live.blocked && switch140(&live, 2, 15, 0) != -EBUSY)
					return -EIO;
				printk(KERN_INFO "V141_RX %u %u %u %d %u %u %u %u %x %x\n",
				       i, fault, gates, rc, bank.writes, live.active, live.held,
				       live.blocked, bank.values[0], bank.values[3]);
			}
	return 0;
}
