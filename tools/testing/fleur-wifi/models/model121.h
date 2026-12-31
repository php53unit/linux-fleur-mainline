static struct { unsigned long mcu_base, mcu_conn_hif_on_base; } reg121;
static u32 pc121, dbg121, calls121, reads121, logs121[3], out121;

static int denied121(void)
{
	calls121++;
	return 0;
}

static u32 read121(unsigned long addr)
{
	if (addr == 0x1800216c)
		return dbg121;
	if (addr == 0x40000104) {
		reads121++;
		return pc121;
	}
	bad120 = true;
	return 0;
}

/* Сохраняем аргументы включённой диагностики без вывода в консоль. */
static void log121(const char *fmt, u32 value)
{
	if (out121 < 3)
		logs121[out121++] = value;
	else
		bad120 = true;
}
#include "extract121.h"

static int run121(void)
{
	static const u32 pcs[][2] = {{0,0},{~0U,~0U},{0x100,0x100},{0x100,0x104},{0,0x104}};
	static const u32 dbg[] = {0,1,~0U,0x1d1e};
	u32 i, j, lost, timeout, before, after;
	int rc;

	reg121.mcu_base = 0x18002000;
	reg121.mcu_conn_hif_on_base = 0;
	calls121 = reads121 = 0;
	if (consys_read_cpupcr() || reads121 || consys_polling_goto_idle() != -1)
		return -EIO;
	reg121.mcu_conn_hif_on_base = 0x40000000;
	/* За пределами окна отказ обязан дойти до вызывающего кода. */
	if (!mtk_consys_check_reg_readable_by_addr(0x18007104) ||
	    !mtk_consys_check_reg_readable_by_addr(0x40000fff) ||
	    mtk_consys_check_reg_readable_by_addr(0x40001000) || calls121 != 1)
		return -EIO;
	for (lost = 0; lost < 2; lost++)
	for (timeout = 0; timeout < 2; timeout++)
	for (i = 0; i < ARRAY_SIZE(pcs); i++)
	for (j = 0; j < ARRAY_SIZE(dbg); j++) {
		calls121 = reads121 = out121 = 0;
		bad120 = false;
		reg120.ap_rgu_base = 0x3000;
		reg120.mcu_base = 0x2000;
		writes120 = bit120 = n120 = delay120 = 0;
		loss120 = lost ? 3 : 0;
		trace120 = timeout ? 6 : 0;
		pc121 = pcs[i][0];
		before = consys_read_cpupcr();
		consys_hw_reset_bit_set_120(1);
		consys_hw_reset_bit_set_120(0);
		pc121 = pcs[i][1];
		dbg121 = dbg[j];
		rc = consys_polling_goto_idle();
		after = consys_read_cpupcr();
		if (bad120 || out121 != 3 || reads121 != 3 || calls121 ||
		    logs121[2] != after || rc != (timeout ? -EIO : 0))
			return -EIO;
		printk(KERN_INFO "V121_ROW %u %u %u %u %x %x %x %x %u\n",
		       lost,timeout,i,j,before,after,logs121[0],logs121[1],!rc);
	}
	return 0;
}
