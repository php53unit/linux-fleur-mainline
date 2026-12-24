/* SPDX-License-Identifier: GPL-2.0-only */
enum phase331 { RESOURCES331, RAIL331, CLOCK331, DOMAIN331, RELEASE331, READY331 };

/* Владелец удерживает ресурсы до остановки. Все вызовы под guard.
 * resources проверяет AXI, IRQ, DMA и исходный сброс MCU без записи.
 * proof подтверждает GPS29, блокировку 18 и покой GPS/DMA в этом сеансе.
 * ready требует нового ответа MCU, одного уровня 0x1d1e недостаточно.
 * off обязан учитывать частичный успех on, включая тайм-аут SSPM. */
struct start331 {
	const struct resource *axi;
	int irq;
	u64 dma_mask;
	int (*resources)(struct start331 *);
	int (*proof)(struct start331 *);
	int (*switch_power)(struct start331 *, enum phase331, bool);
	int (*ready)(struct start331 *);
	enum phase331 attempted;
	int stop_error;
};

static int stop331(struct start331 *p)
{
	/* Если сброс не подтверждён, нижние уровни питания сохраняем. */
	while (p->attempted >= RAIL331) {
		p->stop_error = p->switch_power(p, p->attempted, false);
		if (p->stop_error)
			return p->stop_error;
		p->attempted--;
	}
	return 0;
}

/* Проверяем окно до отображения и достижимость всего пула без усечения. */
static int resources_ok331(struct start331 *p, const struct reserved_mem *wifi)
{
	const struct resource *r = p->axi;

	if (!r || resource_type(r) != IORESOURCE_MEM || !r->start ||
	    r->end < r->start || !IS_ALIGNED(r->start, 4) ||
	    resource_size(r) < sizeof(u32) || p->irq <= 0)
		return -ENODEV;
	if ((p->dma_mask & (p->dma_mask + 1)) ||
	    wifi->base + wifi->size - 1 > p->dma_mask)
		return -ERANGE;
	return 0;
}

static __used int run331(struct session318 *s, struct start331 *p)
{
	enum phase331 phase;
	int rc = -EACCES;

	if (!s || !s->mem || !s->validate || !p || !p->resources ||
	    !p->proof || !p->switch_power || !p->ready)
		return -EINVAL;
	mutex_lock(&s->guard);
	if (s->failed || s->step != 4 || p->attempted || p->stop_error)
		goto out;
	/* Передаём завершённый транспорт одному запуску без повторного SET. */
	s->failed = true;
	rc = miel_emi_check(s->mem->conn, s->mem->wifi);
	if (!rc)
		rc = resources_ok331(p, s->mem->wifi);
	if (!rc)
		rc = p->resources(p);
	for (phase = RAIL331; !rc && phase <= READY331; phase++) {
		rc = s->validate(s, 4);
		if (!rc)
			rc = p->proof(p);
		if (!rc)
			rc = verify318(s);
		if (rc)
			break;
		if (phase == READY331) {
			rc = p->ready(p);
			break;
		}
		p->attempted = phase;
		rc = p->switch_power(p, phase, true);
	}
	if (rc)
		stop331(p);
out:
	mutex_unlock(&s->guard);
	return rc;
}
