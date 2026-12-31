struct adapter166;
struct chip166 {
	u8 reserved[456];
	void (*dumpwfsyscpupcr)(struct adapter166 *);
};

struct adapter166 {
	struct chip166 *chip_info;
	bool fgIsFwOwn;
	u32 trace;
};

static void record166(struct adapter166 *adapter)
{
	adapter->trace = adapter->trace * 10 + 4;
}

#include "extract166.h"

static int run166(void)
{
	struct chip166 chip = {};
	struct adapter166 adapter = { .chip_info = &chip };
	u32 i;

	/* Вторую пару прогоняем с тестовым указателем для обеих ветвей. */
	BUILD_BUG_ON(offsetof(struct chip166, dumpwfsyscpupcr) != 456);
	for (i = 0; i < 4; i++) {
		adapter.fgIsFwOwn = i & 1;
		adapter.trace = 0;
		chip.dumpwfsyscpupcr = i & 2 ? record166 : NULL;
		debug166(&adapter);
		printk(KERN_INFO "V166_PCR %u %u\n", i, adapter.trace);
	}
	return 0;
}
