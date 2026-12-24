static struct {
	u32 timeout_ms, timeout2_ms, enable_timeout, enable_slave_err, enable_irq, state;
} config128;
static u32 reg128[3], n128;

/* Проверяем порядок двух таймеров и управляющего слова в ОЗУ гостя. */
static void write128(u32 value, u32 index)
{
	if (index != n128 || index >= ARRAY_SIZE(reg128)) {
		n128 = 99;
		return;
	}
	reg128[n128++] = value;
}
#include "extract128.h"

static int run128(void)
{
	u32 i, v;

	for (i = 0; i < 8; i++) {
		config128.timeout_ms = 100;
		config128.timeout2_ms = 2000;
		config128.enable_timeout = i & 1;
		config128.enable_slave_err = i & 2;
		config128.enable_irq = i & 4;
		config128.state = n128 = 0;
		systracker_enable_default();
		if (n128 != 3 || config128.state != 1)
			return -EIO;
		printk(KERN_INFO "V128_CFG %u %u %u %u %x\n", i, BUS_DBG_BUS_MHZ,
		       reg128[0],reg128[1],reg128[2]);
	}
	/* Маски распознают направление, но не подтверждают источник ошибки. */
	for (i = 0; i < 18; i++) {
		v = i == 16 ? ~0U : i == 17 ? 0x90000002 :
		    ((i & 3) << 8) | ((i >> 2) << 20);
		printk(KERN_INFO "V128_STA %x %u %u %u\n", v,
		       !!(v & (BUS_DBG_CON_IRQ_AR_STA0 | BUS_DBG_CON_IRQ_AR_STA1)),
		       !!(v & (BUS_DBG_CON_IRQ_AW_STA0 | BUS_DBG_CON_IRQ_AW_STA1)),
		       !!(v & BUS_DBG_CON_TIMEOUT));
	}
	return 0;
}
