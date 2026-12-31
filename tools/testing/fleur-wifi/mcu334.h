// SPDX-License-Identifier: GPL-2.0-only
#include <linux/reset.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
static_assert(MT6785_TOPRGU_CONN_MCU_RST == 12);

/* Владелец держит эксклюзивный reset12 и окно MCU. boot_count отражает
 * только завершённые запуски этого MCU, без отложенных событий прошлой
 * эпохи. Счётчик живёт вне сбрасываемого домена. Подмена его числом
 * вызовов deassert или уровнем COM_REG0 недопустима. */
struct boot334 {
	struct conn333 conn;
	struct reset_control *rst;
	const struct resource *window;
	void __iomem *base;
	int (*resources)(struct start331 *);
	int (*boot_count)(struct boot334 *, u64 *);
	int (*live)(struct boot334 *);
	int (*quiescent)(struct boot334 *);
	u64 before;
	bool attempted;
};

#ifdef VIRT318
static int status334(struct boot334 *);
static int set334(struct boot334 *, bool);
static u32 sample334(struct boot334 *);
#else
static int status334(struct boot334 *b)
{
	return reset_control_status(b->rst);
}

static int set334(struct boot334 *b, bool asserted)
{
	return asserted ? reset_control_assert(b->rst) : reset_control_deassert(b->rst);
}

/* Только COM_REG0 при действующем допуске владельца к окну MCU. */
static u32 sample334(struct boot334 *b)
{
	return readl(b->base + 0x600);
}
#endif

static struct boot334 *boot334_of(struct start331 *path)
{
	return container_of(conn333_of(path), struct boot334, conn);
}

static int expect334(struct boot334 *b, bool asserted)
{
	int rc = status334(b);

	return rc < 0 ? rc : (!!rc == asserted ? 0 : -ESTALE);
}

static int resources334(struct start331 *path)
{
	struct boot334 *b = boot334_of(path);

	return b->resources(path) ?: expect334(b, true);
}

static int reset334(struct start331 *path, bool release)
{
	struct boot334 *b = boot334_of(path);
	int rc;

	if (!release) {
		if (!b->attempted)
			return expect334(b, true);
		rc = b->quiescent(b);
		if (!rc)
			rc = set334(b, true);
		return rc ?: expect334(b, true);
	}
	rc = expect334(b, true);
	if (!rc)
		rc = b->boot_count(b, &b->before);
	if (rc || b->before == U64_MAX)
		return rc ?: -EOVERFLOW;
	rc = expect334(b, true);
	if (rc)
		return rc;
	/* При ошибке deassert запрос уже мог дойти до TOPRGU. */
	b->attempted = true;
	rc = set334(b, false);
	return rc ?: expect334(b, false);
}

static int accessible334(struct boot334 *b)
{
	struct conn333 *c = &b->conn;
	int rc;

	scoped_guard(mutex, &c->sp->lock) {
		rc = state333(c);
	}
	return rc ?: expect334(b, false) ?: b->live(b);
}

static int ready334(struct start331 *path)
{
	struct boot334 *b = boot334_of(path);
	u64 count;
	u32 word;
	int i, rc;

	/* Пропускаем старый уровень до независимого события. Не читаем
	 * отключённое окно и не принимаем два запуска за один. */
	for (i = 0; i < 42; i++) {
		rc = accessible334(b);
		if (!rc)
			rc = b->boot_count(b, &count);
		if (rc)
			return rc;
		if (count < b->before || count > b->before + 1)
			return -ESTALE;
		if (count == b->before + 1) {
			rc = accessible334(b);
			if (rc)
				return rc;
			word = sample334(b);
			if (word == U32_MAX || word == 0xdeadfeed)
				return -EIO;
			if (word == 0x1d1e) {
				rc = b->boot_count(b, &count);
				if (rc || count != b->before + 1)
					return rc ?: -ESTALE;
				return accessible334(b);
			}
		}
		if (i < 41)
			usleep_range(5000, 6000);
	}
	return -ETIMEDOUT;
}

static __used int run334(struct session318 *s, struct boot334 *b)
{
	if (!b || IS_ERR_OR_NULL(b->rst) || IS_ERR_OR_NULL(b->base) ||
	    !b->window || resource_type(b->window) != IORESOURCE_MEM ||
	    b->window->start != 0x18002000 || b->window->end != 0x18002fff ||
	    !b->resources || !b->boot_count || !b->live || !b->quiescent)
		return -ENODEV;
	b->conn.resources = resources334;
	b->conn.reset = reset334;
	b->conn.power.path.ready = ready334;
	return run333(s, &b->conn);
}
