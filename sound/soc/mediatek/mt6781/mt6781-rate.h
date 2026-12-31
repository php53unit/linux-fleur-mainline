/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MT6781_RATE_H
#define MT6781_RATE_H

/* Код частоты для MEMIF и IRQ. Отрицательное значение означает отказ. */
static inline int mt6781_rate_code(unsigned int rate)
{
	switch (rate) {
	case 8000: return 0;
	case 11025: return 1;
	case 12000: return 2;
	case 16000: return 4;
	case 22050: return 5;
	case 24000: return 6;
	case 32000: return 8;
	case 44100: return 9;
	case 48000: return 10;
	default: return -1;
	}
}

#endif
