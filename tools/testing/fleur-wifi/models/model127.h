/* Индексы заглушек не являются физическими адресами. */
enum {
 R127_POWERON_CONFIG_EN, R127_CONN_PWR_CON, R127_PWR_STATUS, R127_PWR_STATUS_2ND,
 R127_INFRA_TOPAXI_PROTECTEN_1_SET, R127_INFRA_TOPAXI_PROTECTEN_SET,
 R127_INFRA_TOPAXI_PROTECTEN_1_CLR, R127_INFRA_TOPAXI_PROTECTEN_CLR,
 R127_INFRA_TOPAXI_PROTECTEN_STA1_1, R127_INFRA_TOPAXI_PROTECTEN_STA1
};
static u32 mode127, step127, wait127, ctrl127, trace127, ack127, base127, cfgval127;
static bool on127, bad127;

static void cfg127(u32 addr, u32 value)
{
	if (addr != 0x1440)
		bad127 = true;
	cfgval127 = value;
}

static void wr127(int reg, u32 val)
{
	u32 id = val == BIT(18) ? 1 : val == BIT(14) ? 2 :
		 val == BIT(13) ? 3 : val == BIT(16) ? 4 : 0;

	if (reg == R127_POWERON_CONFIG_EN)
		return;
	if (reg == R127_CONN_PWR_CON) {
		ctrl127 = val;
		return;
	}
	if (!id || reg != R127_INFRA_TOPAXI_PROTECTEN_1_SET + (id != 1) + 2*on127)
		bad127 = true;
	trace127 = trace127 * 10 + id;
	/* Режим 8 удерживает защиту даже после команды снятия. */
	if (on127 && mode127 != 8)
		ack127 &= ~val;
	if (!on127 && mode127 != 2+step127 && mode127 != 7)
		ack127 |= val;
}

static u32 rd127(int reg)
{
	if (reg == R127_CONN_PWR_CON)
		return ctrl127;
	if (reg == R127_PWR_STATUS || reg == R127_PWR_STATUS_2ND) {
		bool state = on127;
		if ((mode127 == 6 && reg == R127_PWR_STATUS_2ND) ||
		    (mode127 == 1 && wait127 == step127))
			state = !state;
		return state ? BIT(1) : 0;
	}
	if (on127 || reg != R127_INFRA_TOPAXI_PROTECTEN_STA1_1 + (step127 != 0))
		bad127 = true;
	if (mode127 == 7)
		return ~0U;
	if (mode127 == 1 && wait127 == step127)
		return 0;
	return ack127;
}
#include "extract127.h"

static int run127(void)
{
	u32 on, power, isolated, error;
	int rc;

	base127 = 0x1000;
	consys_bus_timeout_config_mt6781_gen();
	if (bad127 || cfgval127 != 0x90000002)
		return -EIO;
	for (on = 0; on < 2; on++)
		for (mode127 = 0; mode127 < 9; mode127++) {
			on127 = on;
			ctrl127 = on ? 18 : 13;
			ack127 = on ? 0x56000 : 0;
			trace127 = wait127 = 0;
			rc = spm_mtcmos_ctrl_conn(on);
			if (bad127)
				return -EIO;
			printk(KERN_INFO "V127_PG %u %u %d %u %u %u %x %x\n",
			       on,mode127,rc,trace127,step127,wait127,ctrl127,ack127);
		}
	/* Политика стенда: без подтверждения питания и снятия защиты
	 * даже имитация чтения не запускается. */
	for (power = 0; power < 3; power++)
		for (isolated = 0; isolated < 2; isolated++)
			for (error = 0; error < 5; error++) {
				bool issue = power == 1 && !isolated;

				rc = !issue ? -EHOSTDOWN : error == 1 ? -ETIMEDOUT :
				     error ? -EIO : 0;
				printk(KERN_INFO "V127_HIF %u %u %u %u %d\n",
				       power,isolated,error,issue,rc);
			}
	return 0;
}
