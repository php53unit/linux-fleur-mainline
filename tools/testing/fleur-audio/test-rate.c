// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "../../../sound/soc/mediatek/mt6781/mt6781-rate.h"
#include "../../../sound/soc/mediatek/mt6781/mt6781-regs.h"

int main(void)
{
	assert(mt6781_rate_code(8000) == 0);
	assert(mt6781_rate_code(16000) == 4);
	assert(mt6781_rate_code(32000) == 8);
	assert(mt6781_rate_code(44100) == 9);
	assert(mt6781_rate_code(48000) == 10);
	assert(mt6781_rate_code(0) < 0);
	assert(mt6781_rate_code(192001) < 0);
	/* VUL12 использует выходы 21/22, а не выходы sidetone 19/20. */
	assert(AFE_CONN21 == 0x470 && AFE_CONN22 == 0x474);
	assert(AFE_DL1_BASE == 0x54 && AFE_VUL12_BASE == 0x37c);
	assert(AFE_IRQ_MCU_STATUS == 0x3a4 && AFE_IRQ_MCU_CLR == 0x3a8);
	return 0;
}
