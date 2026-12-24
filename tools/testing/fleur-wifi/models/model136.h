struct buffer136 { void *AllocVa; u32 AllocSize; };
struct trace136 {
	u32 ready_at, polls, delays, requests, writes, reg;
	bool bad;
};

static void read136(struct trace136 *t, u32 addr, u32 *value)
{
	if (addr != 0x4154)
		t->bad = true;
	/* Отделяем опросы от чтений перед включением и снятием защиты. */
	if (t->writes == 1 && ++t->polls >= t->ready_at)
		t->reg |= BIT(16);
	*value = t->reg;
}

static void write136(struct trace136 *t, u32 addr, u32 value)
{
	u32 expected[] = {t->reg | 1, 0x20, 0x30, t->reg & ~1U};
	u32 target = t->writes == 0 || t->writes == 3 ? 0x4154 : 0x4100;

	if (addr != target || t->writes >= ARRAY_SIZE(expected) || value != expected[t->writes])
		t->bad = true;
	if (addr == 0x4154)
		t->reg = value;
	t->writes++;
}

#define PCIE_HIF_BASE 0x4000
#define CONN_HIF_RST 0x4100
#define kalDevRegRead read136
#define kalDevRegWrite write136
#define kalUdelay(us) (prGlueInfo->delays += (us))
#define DBGLOG(...) do {} while (0)
#define glSetRstReason(...) do {} while (0)
#define GL_RESET_TRIGGER(...) (prGlueInfo->requests++)
#include "extract136.h"
#undef GL_RESET_TRIGGER
#undef glSetRstReason
#undef DBGLOG
#undef kalUdelay
#undef kalDevRegWrite
#undef kalDevRegRead
#undef CONN_HIF_RST
#undef PCIE_HIF_BASE
#undef CONN_HIF_PDMA_CSR_PDMA_SLP_PROT_ADDR
#undef CONN_HIF_PDMA_CSR_PDMA_SLP_PROT_PDMA_AXI_SLPPROT_ENABLE_MASK
#undef CONN_HIF_PDMA_CSR_PDMA_SLP_PROT_PDMA_AXI_SLPPROT_RDY_MASK

static int run136(void)
{
	u32 samples[] = {0, 1, 2, 19999, 20000, 20001};
	u32 i, flags;

	for (i = 0; i < ARRAY_SIZE(samples); i++)
		for (flags = 0; flags < 24; flags++) {
			struct trace135 dma = {.mask = 8, .busy = flags & 1 ? 101 : 0};
			struct trace136 t = {.ready_at = samples[i], .reg = 0x80};

			/* До настройки PDMA новый владелец уже очистил буфер события.
			 * Меняем момент записи старого владельца и выбор той же ячейки.
			 */
			u32 slots[2] = {0, 0};
			u32 *target = &slots[!(flags & 4)];
			struct buffer136 buf = {target, sizeof(*target)};
			u32 phase = flags >> 3;

			/* Ноль означает уже установленный RDY до запроса. */
			if (!t.ready_at)
				t.reg |= BIT(16);
			if (phase == 0)
				slots[0] = 1;
			clear136(&buf);
			if (phase == 1)
				slots[0] = 1;
			stop135(&dma);
			sequence136(&t, flags & 2);
			if (t.bad)
				return -EINVAL;
			if (phase == 2)
				slots[0] = 1;
			printk(KERN_INFO "V136_ROW %u %u %u %u %u %u %u %x %u\n",
			       samples[i], flags, dma.idle, t.polls, t.delays, t.requests,
			       t.writes, t.reg, *target);
		}
	return 0;
}
