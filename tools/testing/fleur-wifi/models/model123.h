static int run123(void)
{
	static const struct { u32 off, val, mask; } ops[] = {
#include "extract122.h"
#include "extract123.h"
	};
	u32 stop, fault, i;

	for (stop = 0; stop <= ARRAY_SIZE(ops); stop++)
	for (fault = 0; fault <= (stop == ARRAY_SIZE(ops) ? 4 : 0); fault++) {
		u32 sel = 0xa5000081, probe = 0xdeadbeef, reads = 0;
		u32 old_sel = sel, old_probe = probe, a, b;
		bool touched = false, conflict, ok;

		/* Весь обмен происходит в локальных переменных гостя. */
		for (i = 0; i < stop; i++) {
			switch (ops[i].off) {
			case 0x14:
				sel = (sel & ~ops[i].mask) | (ops[i].val & ops[i].mask);
				break;
			case 0x40:
				if (ops[i].mask)
					return -EIO;
				probe = ops[i].val;
				touched = true;
				break;
			case 0x104:
				reads++;
				break;
			default:
				return -EIO;
			}
		}
		a = sel;
		b = probe;
		/* Независимый бит меняется всегда, чужие настройки не затираем. */
		sel ^= BIT(16);
		if (fault == 3)
			sel ^= BIT(1);
		if (fault == 4)
			probe ^= BIT(0);
		conflict = ((sel ^ a) & 0x7e) || (touched && probe != b);
		if (!conflict) {
			if (touched && fault != 1)
				probe = old_probe;
			if (stop && fault != 2)
				sel = (sel & ~0x7eU) | (old_sel & 0x7e);
		}
		ok = !conflict && !((sel ^ old_sel) & 0x7e) && probe == old_probe;
		printk(KERN_INFO "V123_ROW %u %u %u %x %x %x %x %u %u\n",
		       stop,fault,reads,a,b,sel,probe,conflict,ok);
	}
	return 0;
}
