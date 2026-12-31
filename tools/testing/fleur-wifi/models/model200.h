enum owner200 { HIF200, RESET200, OWNERS200 };

struct hold200 {
	u64 last;
	bool held;
};

/* Операции выполняет один поток. Номер запроса не переиспользуется
 * даже после снятия запрета, чтобы повтор не изменил глубину IRQ. */
static bool change200(unsigned int irq, struct hold200 *h, u64 id, bool take)
{
	if (take) {
		if (h->held || id <= h->last)
			return false;
		disable_irq_nosync(irq);
		h->last = id;
		h->held = true;
	} else {
		if (!h->held || id != h->last)
			return false;
		h->held = false;
		enable_irq(irq);
	}
	return true;
}

static int run200(unsigned int irq)
{
	struct hold200 h[OWNERS200] = {};
	DECLARE_COMPLETION_ONSTACK(done);
	unsigned int round, i;
	int ret;

	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, 0, "fleur-holds", &done);
	if (ret)
		return ret;
	for (round = 0; round < 2; round++) {
		struct hold200 *first = &h[round], *last = &h[1 - round];
		u64 id = round + 1;
		bool masked, pending;

		ret = -EIO;
		if (!change200(irq, &h[HIF200], id, true) ||
		    !change200(irq, &h[RESET200], id, true) ||
		    change200(irq, last, id, true) ||
		    irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true) ||
		    !change200(irq, first, id, false) ||
		    change200(irq, first, id, false) ||
		    change200(irq, first, id, true) ||
		    change200(irq, last, id - 1, false))
			break;
		if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
		    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending) ||
		    completion_done(&done))
			break;
		printk(KERN_INFO "V200_HELD %u %u %u %u %u\n", round,
		       h[HIF200].held, h[RESET200].held, masked, pending);
		if (!change200(irq, last, id, false) ||
		    !wait_for_completion_timeout(&done, msecs_to_jiffies(100)))
			break;
		synchronize_irq(irq);
		if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
		    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending))
			break;
		printk(KERN_INFO "V200_OPEN %u %u %u %u\n", round, masked,
		       pending, completion_done(&done));
		ret = 0;
	}
	for (i = 0; i < OWNERS200; i++)
		if (h[i].held)
			change200(irq, &h[i], h[i].last, false);
	free_irq(irq, &done);
	return ret;
}
