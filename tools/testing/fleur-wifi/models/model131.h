static int hw131, sw131, calls131, poll131, sleep131, put131, unlock131, mode131;
struct mode131 { int u4Enable, u4Mode; };

#define WMT_ERR_FUNC(...) do {} while (0)
#define WIFI_ERR_FUNC(...) do {} while (0)
#define WIFI_INFO_FUNC(...) do {} while (0)
#define WIFI_WARN_FUNC(...) do {} while (0)
#define MTK_WCN_BOOL_FALSE 0
#define RESET_FAIL 0
#define RESET_SUCCESS 1
#define WLAN_MODE_STA_P2P 1
#define WLAN_MODE_AP 2
#define WLAN_MODE_STA_AP_P2P 3
#include "extract131.h"
#undef WLAN_MODE_STA_AP_P2P
#undef WLAN_MODE_AP
#undef WLAN_MODE_STA_P2P
#undef RESET_SUCCESS
#undef RESET_FAIL
#undef MTK_WCN_BOOL_FALSE
#undef WIFI_WARN_FUNC
#undef WIFI_INFO_FUNC
#undef WIFI_ERR_FUNC
#undef WMT_ERR_FUNC

static int run131(void)
{
	int h, s, i;

	/* Номер первой успешной попытки 11 означает исчерпание бюджета. */
	for (h = 1; h <= 11; h++)
		for (s = 1; s <= 11; s++) {
			int ok;

			hw131 = sw131 = 0;
			ok = retry131(h, s);
			printk(KERN_INFO "V131_RST %d %d %d %d %d\n", h, s, hw131, sw131, ok);
		}
	for (i = 0; i < 12; i++) {
		int ret;

		calls131 = poll131 = sleep131 = put131 = unlock131 = 0;
		mode131 = -1;
		/* Сценарии 4–6 проверяют появление интерфейса на границе тайм-аута. */
		ret = end131(i != 0, i != 1, i != 2, i != 3,
			     i >= 4 && i <= 6 ? i + 5 : 0, i >= 8 ? i - 8 : 1, i == 7);
		printk(KERN_INFO "V131_END %d %d %d %d %d %d %d %d\n",
		       i, ret, calls131, poll131, sleep131, mode131, put131, unlock131);
	}
	return 0;
}
