struct adapter134 { u8 ucCmdSeqNum; };
struct event134 { u8 ucEID, ucSeqNum, ucStatus; };

#define INIT_EVENT_ID_CMD_RESULT 1
#define WLAN_STATUS_FAILURE false
#define WLAN_STATUS_SUCCESS true
#include "extract134.h"
#undef INIT_EVENT_ID_CMD_RESULT
#undef WLAN_STATUS_FAILURE
#undef WLAN_STATUS_SUCCESS

static int run134(void)
{
	struct adapter134 adapter = {};
	struct event134 old = {1, 0, 0};
	u32 i, flags;

	reset134(&adapter);
	old.ucSeqNum = next134(&adapter);
	/* Сохраняем первый ответ и сравниваем его с каждым следующим номером. */
	for (i = 1; i <= 256; i++) {
		u8 seq = next134(&adapter);

		printk(KERN_INFO "V134_SEQ %u %u %u\n", i, seq, accept134(&old, seq));
	}

	for (i = 0; i < 256; i++) {
		u8 seq;

		adapter.ucCmdSeqNum = i;
		reset134(&adapter);
		seq = next134(&adapter);
		printk(KERN_INFO "V134_RST %u %u %u\n", i, seq, accept134(&old, seq));
	}

	/* Происхождение ответа известно стенду, но не входит в поля CMD_RESULT. */
	for (flags = 0; flags < 16; flags++) {
		struct event134 event = {flags & 1 ? 2 : 1, flags & 2 ? 0 : 1,
					 !!(flags & 4)};
		bool accepted = accept134(&event, old.ucSeqNum);

		printk(KERN_INFO "V134_ACK %u %u %u\n", flags, accepted,
		       accepted && (flags & 8));
	}
	return 0;
}
