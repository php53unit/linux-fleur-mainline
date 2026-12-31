static int result126;
static u32 failures126;
static u64 trace126;
static bool hooks126;

static void event126(u32 step) { trace126 = trace126 * 10 + step; }
static void status126(int on) { event126(on ? 1 : 9); }
static void patch126(int on) { event126(2); }
static void infra126(void) { event126(3); }
static void pdma126(int on) { event126(on ? 4 : 8); }
static int gpio126(void)
{
	event126(0);
	return failures126 & 4 ? -EINVAL : 0;
}
static int power126(int on, u32 clock_type)
{
	event126(on ? 7 : 5);
	if (on)
		return failures126 & 2 ? -ETIMEDOUT : 0;
	return failures126 & 1 ? -EIO : 0;
}
#include "extract126.h"

static int run126(void)
{
	u32 h, mode, cut, i;

	for (h = 0; h < 2; h++)
		for (failures126 = 0; failures126 < 8; failures126++) {
			int off, rc;
			u64 path;

			hooks126 = h;
			trace126 = 0;
			off = pwr_off126(0);
			path = trace126;
			trace126 = 0;
			rc = ctrl126();
			printk(KERN_INFO "V126_PWR %u %u %llu %d %llu %d %d\n",
			       h,failures126,path,off,trace126,result126,rc);
		}
	/* Границы пяти действий HIF. Нечётный такт расположен после
	 * проверки допуска, непосредственно перед условным обращением. */
	for (mode = 0; mode < 4; mode++)
		for (cut = 0; cut <= 10; cut++) {
			u32 generation = 1, done = 0, unsafe = 0;
			bool powered = true, closing = false, allowed = false;

			for (i = 0; i <= 10; i++) {
				if (i == cut) {
					closing = mode == 1;
					powered = mode != 2;
					if (mode >= 2)
						generation++;
				}
				if (!(i & 1)) {
					allowed = powered && !closing && generation == 1;
					continue;
				}
				if (!allowed)
					break;
				/* Внешний обрыв не ждёт завершения принятой операции. */
				if (!powered || generation != 1) {
					unsafe = 1;
					break;
				}
				done++;
			}
			printk(KERN_INFO "V126_HIF %u %u %u %u %u\n",mode,cut,done,
			       unsafe,done == 5 && allowed);
		}
	return 0;
}
