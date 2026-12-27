// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
static u16 crc16(u16 crc, const u8 *p, unsigned int len)
{
	while (len--) {
		crc ^= *p++;
		for (int i = 0; i < 8; i++)
			crc = (crc >> 1) ^ ((crc & 1) ? 0xa001 : 0);
	}
	return crc;
}
#include "stp411.h"
int main(void)
{
	u8 h[4], p[] = { 1, 6, 2, 0, 0, 1, 0, 0 };
	u16 crc = crc16(0, p, 6);
	p[6] = crc;
	p[7] = crc >> 8;
	assert(stp411_header(h, 7, 6, 4, 6) == 0);
	assert(h[0] == 0xbe && h[1] == 0x40 && h[2] == 6);
	assert(stp411_length(h) == 6 && stp411_crc_ok(p, 6));
	p[3] ^= 1;
	assert(!stp411_crc_ok(p, 6));
	h[3] ^= 1;
	assert(stp411_length(h) == -EBADMSG);
	assert(stp411_header(h, 8, 0, 0, 1) == -EINVAL);
	assert(stp411_header(h, 0, 0, 0, 4096) == -EINVAL);
	assert(stp411_header(h, 0, 0, 0, 4095) == 0);
	assert(stp411_length(h) == 4095);
	assert(stp411_rxseq(0, 7) == 0 && stp411_rxseq(0, 0) == 1);
	assert(stp411_rxseq(0, 4) == -ESTALE);
	puts("MIEL_STP411_OK");
	return 0;
}
