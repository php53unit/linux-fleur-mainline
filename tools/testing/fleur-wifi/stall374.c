// Только QEMU virt, один vCPU без ОС. Никакого кода для образа телефона.
typedef unsigned int u32;
#define REG(type, addr) (*(volatile type *)(addr))
#define PCI(type, off) REG(type, 0x4010008000UL + (off))
#define BAR 0x10000000UL
#define RELOAD REG(unsigned short, BAR + 12)

static inline void unlock(void)
{
	RELOAD = 0x80;
	RELOAD = 0x86;
}

void _start(void)
{
	asm volatile("msr daifset, #15");
	if (PCI(u32, 0) != 0x25ab8086)
		for (;;) {}
	PCI(u32, 0x10) = BAR;
	PCI(unsigned short, 4) = 2;
	PCI(unsigned short, 0x60) = 3;
	// Две ступени по образцу drivers/watchdog/i6300esb.c.
	unlock();
	REG(u32, BAR) = 512;
	unlock();
	REG(u32, BAR + 4) = 512;
	unlock();
	RELOAD = 0x100;
	PCI(unsigned char, 0x68) = MODE ? 2 : 0;
	if ((PCI(unsigned char, 0x68) & 2) != (MODE ? 2 : 0))
		for (;;) {}
	REG(u32, 0x09000000UL) = '0' + MODE;
	for (;;) {
		if (MODE == 2) {
			unlock();
			RELOAD = 0x100;
		}
	}
}
