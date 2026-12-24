/* AXI проверяет владение только при полной готовности. Запись заменена счётчиком. */
#define HAL_WIFI_FUNC_READY_CHECK(a, b, result) (*(result) = ready132(word))
#define HAL_LP_OWN_RD(a, result) (*(result) = own)
#define HAL_LP_OWN_SET(a, result) ((*requests)++)
#define DBGLOG(...) do {} while (0)
#define u_int8_t u8
#define FALSE false
#define TRUE true
#include "extract133.h"

static bool off133(u32 word, bool own, u32 *requests)
{
	bool off;

	HAL_WIFI_FUNC_OFF_CHECK(NULL, 3, &off);
	return off;
}
#undef HAL_WIFI_FUNC_OFF_CHECK
#undef HAL_WIFI_FUNC_READY_CHECK
#undef HAL_LP_OWN_RD
#undef HAL_LP_OWN_SET
#undef DBGLOG
#undef u_int8_t
#undef TRUE
#undef FALSE

static int run133(void)
{
	u32 addr[] = {0x81020000, 0x81021140, 0x8102fffc, 0x81030000};
	u32 low[] = {0, 2, 4, 6, 0xdead0001};
	u32 high[] = {6, 2, 0xffffffff, 0xdeadfeed};
	u32 i, j, f;

	for (i = 0; i < ARRAY_SIZE(addr); i++) {
		u32 bus = 0;
		bool mapped = map133(addr[i], &bus);
		/* Принимаем только целое слово внутри окна CONN_TOP_MISC_ON. */
		bool valid = mapped && bus >= 0xc0000 && bus <= 0xcfffc && !(bus & 3);

		printk(KERN_INFO "V133_MAP %x %x %x\n", addr[i], bus, valid ? 0x18000000 + bus : 0);
	}
	for (f = 0; f < 32; f++)
		printk(KERN_INFO "V133_STOP %u %u\n", f, stop133(f & 8, f & 7, f & 16));

	for (i = 0; i < ARRAY_SIZE(low); i++)
		for (j = 0; j < ARRAY_SIZE(high); j++)
			for (f = 0; f < 16; f++) {
				u32 requests = 0;
				bool off = off133(low[i], f & 8, &requests);
				bool ready = ready132(high[j]);
				/* Только модель наблюдения перехода. Успех чтений и порядок заданы тестом. */
				bool edge = off && !(low[i] & 6) && ready && (f & 7) == 7 && low[i] != 0xdead0001 &&
					    high[j] != 0xffffffff && high[j] != 0xdeadfeed;

				printk(KERN_INFO "V133_EDGE %x %x %u %u %u %u %u\n",
				       low[i], high[j], f, off, ready, requests, edge);
			}
	return 0;
}
