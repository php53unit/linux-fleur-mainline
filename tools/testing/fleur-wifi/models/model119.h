/* Раздельные синтетические окна, без доступа к устройству. */
static struct { u32 mcu_top_misc_off_base, mcu_base; } reg119 = {0x1000,0x2000};
static u32 chip119, idle119, wait_id119, wait_idle119, polls119;

static u32 read119(u32 addr)
{
	switch (addr) {
	case 0x1010:
		return chip119 == 1 || (chip119 == 2 && wait_id119 < 9) ? 0 : 0x100b0000;
	case 0x101c:
		return chip119 == 3 ? 0 : 2;
	case 0x2000:
	case 0x2004:
		return chip119 == 3 ? 0 : 0x8a00;
	case 0x2600:
		polls119++;
		return idle119 == 0 || (idle119 == 1 && polls119 == 42) ? 0x1d1e :
		       idle119 == 3 ? ~0U : 0;
	default:
		return ~0U;
	}
}
#include "extract119.h"

static int run119(void)
{
	u32 m, pll, saved[2];

	memset(&afe118, 0, sizeof(afe118));
	afe118.mode = 2;
	consys_afe_reg_setting_mt6781_gen();
	saved[0] = afe118.words[12];
	saved[1] = afe118.words[65];
	if (afe118.bad || saved[0] != 0x40088 || saved[1] != 0xa8808800)
		return -EIO;
	for (m = 0; m < 6; m++)
		for (pll = 0; pll < 4; pll++)
			for (chip119 = 0; chip119 < 4; chip119++)
				for (idle119 = 0; idle119 < 4; idle119++) {
					u32 id = 0, fw = 0, idle = 0;
					bool chip, ready, first, last;

					/* Сбой восстановления задаётся отдельно от флагов MCU.
					 * Оба опроса вызываем независимо для сравнения. */
					wait_id119 = wait_idle119 = polls119 = 0;
					afe118.words[12] = (m & 1 || m >= 4) ? saved[0] : 0;
					afe118.words[65] = (m & 2 || m >= 4) ? saved[1] : 0;
					if (m == 4)
						afe118.words[12] ^= 1;
					first = afe118.words[12] == saved[0] && afe118.words[65] == saved[1];
					chip = !polling_consys_chipid_mt6781_gen(&id, &fw);
					ready = !consys_polling_goto_idle_mt6781_gen(&idle);
					if (m == 5)
						afe118.words[65] ^= 1;
					last = afe118.words[12] == saved[0] && afe118.words[65] == saved[1];
					printk(KERN_INFO "V119_ROW %u %u %u %u %d %x %d %u %u %u %d %d\n",
					       m, pll, chip119, idle119, chip, fw, ready,
					       wait_id119, polls119, wait_idle119, first, last);
				}
	return 0;
}
