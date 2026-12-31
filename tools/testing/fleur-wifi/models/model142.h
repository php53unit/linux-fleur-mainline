struct ser142 {
	u32 state, timer, ack, trace;
	bool stopped, enabled, fail;
};

/* Цифры фиксируют порядок эффектов без доступа к MMIO и памяти DMA. */
static bool alloc142(struct ser142 *s)
{
	s->trace = s->fail ? 9 : 1;
	return !s->fail;
}

#define halStartSerTimer(...) (s->timer = HIF_SER_TIMEOUT)
#define nicSerStopTxRx(...) (s->stopped = true)
#define kalDevRegWrite(g, r, v) (s->ack = (v))
#define halWpdmaAllocRing(...) alloc142(s)
#define wlanClearPendingCommandQueue(...) (s->trace = s->trace * 10 + 2)
#define halWpdmaInitRing(...) (s->trace = s->trace * 10 + 3)
#define del_timer_sync(...) (s->timer = 0)
#define halRxReceiveRFBs(...) (s->trace = s->trace * 10 + 4)
#define nicSerStartTxRx(...) do { s->stopped = false; s->trace = s->trace * 10 + 5; } while (0)
#define glSetRstReason(...) (s->trace = 6)
#define GL_RESET_TRIGGER(...) (s->trace = s->trace * 10 + 7)
#include "extract142.h"
#undef halStartSerTimer
#undef nicSerStopTxRx
#undef kalDevRegWrite
#undef halWpdmaAllocRing
#undef wlanClearPendingCommandQueue
#undef halWpdmaInitRing
#undef del_timer_sync
#undef halRxReceiveRFBs
#undef nicSerStartTxRx
#undef glSetRstReason
#undef GL_RESET_TRIGGER

static int run142(void)
{
	int i, j;

	for (i = 0; i < 128; i++) {
		struct ser142 s = { .enabled = i >= 64, .state = i / 16 % 4 };

		step142(&s, (i % 16) << 2);
		printk(KERN_INFO "V142_STEP %d %u %u %u\n", i, s.state, s.ack, s.trace);
	}
	for (i = 0; i < 5; i++) {
		struct ser142 s = { .enabled = true, .fail = i == 1 };

		for (j = 0; j < 4; j++) {
			s.ack = 0;
			step142(&s, BIT(j + 2));
			/* Повтор уже обработанного сигнала не должен продвигать автомат. */
			step142(&s, BIT(j + 2));
			if (i == j + 2 && s.timer)
				timeout142(&s);
			printk(KERN_INFO "V142_SEQ %d %d %u %u %u %u %u\n",
			       i, j, s.state, s.ack, s.timer, s.stopped, s.trace);
			if (i == j + 2)
				break;
		}
	}
	return 0;
}
