// SPDX-License-Identifier: GPL-2.0
#include <linux/init.h>
#include <linux/module.h>
#include "md1-ccif-mmio.h"
#include "md1-stop.h"

struct fixture {
	int fail_step;
	int fail_stop;
	int fail_wait;
	int send_error;
	enum md1_event events[2];
	unsigned int acquired;
	unsigned int received;
	unsigned int boot_stop_calls;
	bool sent;
	bool stop_unconfirmed;
	bool boot_stopped;
};

static int start_step(void *ctx, enum md1_step step)
{
	struct fixture *fixture = ctx;

	if (step != fixture->acquired)
		return -EPROTO;
	fixture->acquired++;
	return step == fixture->fail_step ? -EIO : 0;
}

static int stop_step(void *ctx, enum md1_step step)
{
	struct fixture *fixture = ctx;

	if (step == MD1_RELEASE_BOOT)
		fixture->boot_stop_calls++;
	if (step + 1 != fixture->acquired)
		return -EPROTO;
	if (step == fixture->fail_stop)
		return -EAGAIN;
	if (step == MD1_RELEASE_BOOT)
		fixture->boot_stopped = true;
	fixture->acquired--;
	return 0;
}

static int receive_event(void *ctx, enum md1_event *event, unsigned int timeout_ms)
{
	struct fixture *fixture = ctx;
	unsigned int index = fixture->received++;

	if (!timeout_ms || index >= 2 || fixture->acquired != MD1_STEP_COUNT ||
	    fixture->sent != (index == 1))
		return -EINVAL;
	if (index == fixture->fail_wait)
		return -ETIMEDOUT;
	{
		u8 frame[40] = {}, ring[64] = {};
		u32 length = MD1_CCCI_HEADER_SIZE, cursor = 0;
		unsigned int i;
		int ret;

		put_unaligned_le32(0xaabbaabb, frame);
		switch (fixture->events[index]) {
		case MD1_HS1:
			put_unaligned_le32(MD1_CCCI_INIT_CHECK, frame + 20);
			length += 8;
			break;
		case MD1_HS2:
			break;
		case MD1_EXCEPTION:
			put_unaligned_le32(4, frame + 12);
			put_unaligned_le32(0x45584350, frame + 20);
			break;
		}
		put_unaligned_le32(length, frame + 4);
		put_unaligned_le32(0xccddeeff, frame + 8 + length);
		put_unaligned_le32(0xccddeeff, frame + 12 + length);
		for (i = 0; i < length + 16; i++)
			ring[(60 + i) % sizeof(ring)] = frame[i];
		ret = md1_ccif_ring_event(ring, sizeof(ring), 60,
					  (60 + length + 16) % sizeof(ring),
					  8, event, &cursor);
		if (!ret && cursor != (60 + length + 16) % sizeof(ring))
			return -EINVAL;
		return ret;
	}
}

static int send_runtime(void *ctx)
{
	struct fixture *fixture = ctx;

	if (fixture->received != 1)
		return -EPROTO;
	fixture->sent = true;
	return fixture->send_error;
}

static int confirm_stopped(void *ctx)
{
	struct fixture *fixture = ctx;

	struct md1_stop_status status = {
		.power = fixture->stop_unconfirmed ? BIT(0) : 0,
		.isolation = 3,
		.bus = MD1_BUS_PROT,
		.bus1 = MD1_BUS_PROT1,
	};

	return fixture->boot_stopped && md1_stopped(&status) ? 0 : -ETIMEDOUT;
}

static const struct md1_ccif_ops ops = {
	.start_step = start_step,
	.stop_step = stop_step,
	.receive_event = receive_event,
	.send_runtime = send_runtime,
	.confirm_stopped = confirm_stopped,
};

static int test_invalid_ring(void)
{
	u8 ring[64] = {};
	enum md1_event event;
	u32 next = U32_MAX;

	put_unaligned_le32(0xaabbaabb, ring);
	put_unaligned_le32(16, ring + 4);
	put_unaligned_le32(0xccddeeff, ring + 24);
	put_unaligned_le32(0xccddeeff, ring + 28);
	if (md1_ccif_ring_event(ring, 64, 0, 31, 8, &event, &next) != -EAGAIN ||
	    md1_ccif_ring_event(ring, 64, 64, 32, 8, &event, &next) != -EINVAL)
		return -EINVAL;
	ring[0] ^= 1;
	if (md1_ccif_ring_event(ring, 64, 0, 32, 8, &event, &next) != -EBADMSG)
		return -EINVAL;
	ring[0] ^= 1;
	put_unaligned_le32(U32_MAX, ring + 4);
	if (md1_ccif_ring_event(ring, 64, 0, 32, 8, &event, &next) != -EMSGSIZE)
		return -EINVAL;
	put_unaligned_le32(16, ring + 4);
	ring[24] ^= 1;
	if (md1_ccif_ring_event(ring, 64, 0, 32, 8, &event, &next) != -EBADMSG ||
	    next != U32_MAX)
		return -EINVAL;
	return 0;
}

static int test_stop_status(void)
{
	struct md1_stop_status off = {
		.isolation = 3, .bus = MD1_BUS_PROT, .bus1 = MD1_BUS_PROT1,
	};
	struct md1_stop_status on;

	if (!md1_stopped(&off))
		return -EINVAL;
	on = off;
	on.power = BIT(0);
	if (md1_stopped(&on))
		return -EINVAL;
	on = off;
	on.control = BIT(2);
	if (md1_stopped(&on))
		return -EINVAL;
	on = off;
	on.control = BIT(0);
	if (md1_stopped(&on))
		return -EINVAL;
	on = off;
	on.isolation &= ~BIT(1);
	if (md1_stopped(&on))
		return -EINVAL;
	on = off;
	on.bus &= ~BIT(4);
	if (md1_stopped(&on))
		return -EINVAL;
	on = off;
	on.bus1 = 0;
	return md1_stopped(&on) ? -EINVAL : 0;
}

static int __init test_md1_ccif_init(void)
{
	static const struct {
		int fail_wait;
		int send_error;
		enum md1_event first, second;
		int expected;
	} cases[] = {
		{ -1, 0, MD1_HS1, MD1_HS2, 0 },
		{ 0, 0, MD1_HS1, MD1_HS2, -ETIMEDOUT },
		{ 1, 0, MD1_HS1, MD1_HS2, -ETIMEDOUT },
		{ -1, 0, MD1_HS2, MD1_HS2, -EPROTO },
		{ -1, 0, MD1_HS1, MD1_HS1, -EPROTO },
		{ -1, 0, MD1_EXCEPTION, MD1_HS2, -EIO },
		{ -1, 0, MD1_HS1, MD1_EXCEPTION, -EIO },
		{ -1, -EIO, MD1_HS1, MD1_HS2, -EIO },
	};
	struct fixture fixture;
	struct md1_ccif session = { .ops = &ops, .ctx = &fixture };
	u32 regs[6] = {};
	void __iomem *mmio = (void __force __iomem *)regs;
	enum md1_event event;
	u8 short_hs1[16] = {};
	unsigned int i;

	if (test_invalid_ring() || test_stop_status())
		return -EINVAL;

	if (md1_ccif_kick(mmio, 3) || regs[1] != BIT(3) ||
	    regs[3] != 3 || md1_ccif_kick(mmio, 3) != -EBUSY)
		return -EINVAL;
	writel(0x10004, mmio + MD1_CCIF_RCHNUM);
	if (md1_ccif_take_irq(mmio) != 4 || regs[5] != 4)
		return -EINVAL;
	put_unaligned_le32(MD1_CCCI_INIT_CHECK, short_hs1 + 12);
	if (md1_ccci_boot_event(short_hs1, sizeof(short_hs1), 8, &event) != -EMSGSIZE)
		return -EINVAL;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		fixture = (struct fixture){
			.fail_step = -1, .fail_stop = -1,
			.fail_wait = cases[i].fail_wait,
			.send_error = cases[i].send_error,
			.events = { cases[i].first, cases[i].second },
		};
		if (md1_ccif_start(&session, 100) != cases[i].expected ||
		    (session.steps != (cases[i].expected ? 0 : MD1_STEP_COUNT)) ||
		    md1_ccif_stop(&session) || fixture.acquired)
			return -EINVAL;
	}

	for (i = 0; i < MD1_STEP_COUNT; i++) {
		fixture = (struct fixture){ .fail_step = i, .fail_stop = -1 };
		if (md1_ccif_start(&session, 100) != -EIO ||
		    session.steps || fixture.acquired)
			return -EINVAL;
	}

	fixture = (struct fixture){
		.fail_step = MD1_ENABLE_IRQ, .fail_stop = MD1_ENABLE_DOMAIN,
	};
	if (md1_ccif_start(&session, 100) != -EIO ||
	    session.rollback_error != -EAGAIN ||
	    session.steps != MD1_ENABLE_DOMAIN + 1 ||
	    md1_ccif_start(&session, 100) != -EBUSY)
		return -EINVAL;
	fixture.fail_stop = -1;
	if (md1_ccif_stop(&session) || session.rollback_error || fixture.acquired)
		return -EINVAL;

	fixture = (struct fixture){
		.fail_step = -1, .fail_stop = -1, .fail_wait = 0,
		.stop_unconfirmed = true,
	};
	if (md1_ccif_start(&session, 100) != -ETIMEDOUT ||
	    session.rollback_error != -ETIMEDOUT ||
	    session.steps != MD1_RELEASE_BOOT + 1 || fixture.acquired != MD1_ENABLE_DOMAIN + 1)
		return -EINVAL;
	fixture.stop_unconfirmed = false;
	if (md1_ccif_stop(&session) || session.steps || fixture.acquired ||
	    fixture.boot_stop_calls != 1)
		return -EINVAL;

	pr_info("MIEL_MD1_CCIF_OK cases=%zu invalid_ring=5 stop_status=7\n", ARRAY_SIZE(cases) + MD1_STEP_COUNT + 17);
	return 0;
}
module_init(test_md1_ccif_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU model tests for Miel MD1 CCIF");
