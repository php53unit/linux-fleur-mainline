// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU virt. Модель не обращается к регистрам и проверяет последствия
 * предположения о ACK при выключенном домене CONN. */
#include <stdint.h>
#include <stdio.h>
#include <sys/reboot.h>
#include <unistd.h>

#define B18 (1u << 18)
#define B14 (1u << 14)
#define B13 (1u << 13)
#define B16 (1u << 16)
#define ALL (B18 | B14 | B13 | B16)
#define OFF_ACK (B18 | B16)

struct conn {
	int on;
	uint32_t req;
	int ccif_gated;
};

struct steps {
	unsigned int waits;
	uint32_t pre_ack;
	uint32_t fresh;
};

static uint32_t ack_of(const struct conn *c)
{
	/* Гипотеза: при выключенном домене два канала уже подтверждены. */
	return c->on ? c->req : ((c->req & ALL) | OFF_ACK);
}

static void set_protect(struct conn *c, uint32_t bit, struct steps *s)
{
	int before = !!(ack_of(c) & bit);

	if (before)
		s->pre_ack |= bit;
	c->req |= bit;
	s->waits++;
	if (!before && (ack_of(c) & bit))
		s->fresh |= bit;
}

static void clear_protect(struct conn *c, uint32_t bit)
{
	/* Штатный код после CLR ACK не ждёт. */
	c->req &= ~bit;
}

static void disable_ccif(struct conn *c)
{
	c->ccif_gated = 1;
}

static void enable_ccif(struct conn *c)
{
	c->ccif_gated = 0;
}

static void protect_set(struct conn *c, struct steps *s)
{
	static const uint32_t order[] = { B18, B14, B13, B16 };
	unsigned int i;

	for (i = 0; i < sizeof(order) / sizeof(order[0]); i++)
		set_protect(c, order[i], s);
}

static void conn_off(struct conn *c, struct steps *s)
{
	protect_set(c, s);
	c->on = 0;
}

static void conn_on(struct conn *c)
{
	static const uint32_t order[] = { B16, B13, B14, B18 };
	unsigned int i;

	c->on = 1;
	for (i = 0; i < sizeof(order) / sizeof(order[0]); i++)
		clear_protect(c, order[i]);
}

static int settle(const struct conn *c)
{
	return ack_of(c) == c->req;
}

static int check(void)
{
	static const uint32_t clear_order[] = { B16, B13, B14, B18 };
	unsigned int states = 0, scenarios = 0, fails = 0, i;
	struct steps s;
	struct conn c;

	/* 32 сочетания питания домена и маски запроса при данной гипотезе. */
	for (int on = 0; on <= 1; on++) {
		for (unsigned int sel = 0; sel < 16; sel++) {
			uint32_t mask = 0;

			if (sel & 1)
				mask |= B18;
			if (sel & 2)
				mask |= B14;
			if (sel & 4)
				mask |= B13;
			if (sel & 8)
				mask |= B16;
			c = (struct conn) { .on = on, .req = mask, .ccif_gated = 0 };
			states++;
			if (ack_of(&c) != (on ? mask : (mask | OFF_ACK)))
				fails++;
			if (settle(&c) != (on || (mask & OFF_ACK) == OFF_ACK))
				fails++;
		}
	}
	/* 1. Исходное состояние платы из отчёта v381. */
	c = (struct conn) { .on = 0, .req = 0, .ccif_gated = 0 };
	scenarios++;
	if (ack_of(&c) != OFF_ACK)
		fails++;
	/* 2. Штатное выключение из рабочего состояния. */
	c = (struct conn) { .on = 1, .req = 0, .ccif_gated = 0 };
	s = (struct steps) {};
	conn_off(&c, &s);
	disable_ccif(&c);
	scenarios++;
	if (c.on || c.req != ALL || ack_of(&c) != ALL || c.ccif_gated != 1 ||
	    s.pre_ack != 0 || s.fresh != ALL || s.waits != 4)
		fails++;
	/* 3. Штатное включение из защищённого выключенного состояния. */
	enable_ccif(&c);
	conn_on(&c);
	scenarios++;
	if (!c.on || c.req != 0 || ack_of(&c) != 0 || c.ccif_gated != 0)
		fails++;
	/* 4. Снятие запросов при выключенном домене даёт наблюдённое состояние. */
	c = (struct conn) { .on = 0, .req = ALL, .ccif_gated = 1 };
	for (i = 0; i < sizeof(clear_order) / sizeof(clear_order[0]); i++)
		clear_protect(&c, clear_order[i]);
	scenarios++;
	if (c.req != 0 || ack_of(&c) != OFF_ACK)
		fails++;
	/* 5. Шаги SET из наблюдённого состояния: биты 18 и 16 уже подтверждены. */
	c = (struct conn) { .on = 0, .req = 0, .ccif_gated = 0 };
	s = (struct steps) {};
	protect_set(&c, &s);
	scenarios++;
	if (s.pre_ack != OFF_ACK || s.fresh != (ALL & ~OFF_ACK) || s.waits != 4 ||
	    c.req != ALL || ack_of(&c) != ALL)
		fails++;
	/* 6. Штатный путь включения принимает наблюдённое состояние без ожиданий ACK. */
	c = (struct conn) { .on = 0, .req = 0, .ccif_gated = 0 };
	enable_ccif(&c);
	conn_on(&c);
	scenarios++;
	if (!c.on || c.req != 0 || ack_of(&c) != 0)
		fails++;
	/* 7. Строгая проверка равенства REQ/ACK отвергает наблюдённое состояние. */
	c = (struct conn) { .on = 0, .req = 0, .ccif_gated = 0 };
	scenarios++;
	if (settle(&c))
		fails++;
	c = (struct conn) { .on = 0, .req = ALL, .ccif_gated = 0 };
	if (!settle(&c))
		fails++;
	/* 8. После установки одного бита 18 лишний ACK 16 мешает равенству. */
	c = (struct conn) { .on = 0, .req = 0, .ccif_gated = 0 };
	s = (struct steps) {};
	set_protect(&c, B18, &s);
	scenarios++;
	if (c.req != B18 || (ack_of(&c) & ALL) != OFF_ACK ||
	    !(ack_of(&c) & B18) || settle(&c))
		fails++;
	/* 9. При включённом домене принудительных бит ACK нет. */
	c = (struct conn) { .on = 1, .req = 0, .ccif_gated = 0 };
	scenarios++;
	if (ack_of(&c) != 0)
		fails++;

	puts("V382_BOARD req=00000 ack=50000 ccif=0");
	puts("V382_SEQ preack=50000 new=06000");
	puts("V382_DRIVER off=56000:56000 on=00000:00000 cleared=00000:50000");
	printf("V382_MODEL states=%u scenarios=%u fails=%u\n", states, scenarios, fails);
	return fails != 0;
}

int main(void)
{
	if (getpid() != 1)
		return 1;
	if (check())
		puts("V382_FAIL");
	fflush(stdout);
	return reboot(RB_POWER_OFF);
}
