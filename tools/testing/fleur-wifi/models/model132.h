struct glue132 { bool u4ReadyFlag; };
struct chip132 { u32 sw_sync0, sw_ready_bits, sw_ready_bit_offset; };
struct adapter132 { struct chip132 *chip_info; };

#define mt66xx_chip_info chip132
#define ASSERT(x) WARN_ON(!(x))
#define FALSE false
#define TRUE true
/* Подставляем слово без MMIO. Статус чтения учитываем отдельно от маски. */
#define HAL_MCR_RD(adapter, addr, dst) do { *(dst) = word; } while (0)
#include "extract132.h"

static bool ready132(u32 word)
{
	struct chip132 chip = {0x81021140, 3, 1};
	struct adapter132 adapter = {&chip}, *ad = &adapter;
	bool match;

	HAL_WIFI_FUNC_READY_CHECK(ad, chip.sw_ready_bits, &match);
	return match;
}

static int run132(void)
{
	u32 words[] = {0, 2, 4, 6, 7, 0xffffffff, 0xdeadfeed, 0xdead0001};
	u32 i, flags;

	for (i = 0; i < ARRAY_SIZE(words); i++) {
		u32 word = words[i];
		bool match = ready132(word);
		for (flags = 0; flags < 32; flags++) {
			struct glue132 glue = {!!(flags & 2)};
			bool driver = driver132(flags & 1 ? &glue : NULL, flags & 4);
			/* Условие стенда для синтетической выборки текущего запуска. */
			bool sample = driver && match && (flags & 8) && (flags & 16) &&
				      word != 0xffffffff && word != 0xdeadfeed;

			printk(KERN_INFO "V132_ROW %x %u %u %u %u %u\n",
			       word, flags, hif132(), match, driver, sample);
		}
	}
	return 0;
}
#undef HAL_WIFI_FUNC_READY_CHECK
#undef HAL_MCR_RD
#undef TRUE
#undef FALSE
#undef ASSERT
#undef mt66xx_chip_info
