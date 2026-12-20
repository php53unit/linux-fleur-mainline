#include <linux/workqueue.h>

struct release201 {
	struct work_struct work;
	struct completion ready;
	struct mutex *lock;
	struct hold200 *hold;
	unsigned int irq, cpu;
	bool accepted, stopping;
	unsigned int runs;
};

static void worker201(struct work_struct *work)
{
	struct release201 *r = container_of(work, struct release201, work);

	r->cpu = get_cpu();
	put_cpu();
	complete(&r->ready);
	mutex_lock(r->lock);
	r->runs++;
	if (!r->stopping)
		r->accepted = change200(r->irq, r->hold, 1, false);
	mutex_unlock(r->lock);
}

static int run201(unsigned int irq)
{
	struct hold200 h[OWNERS200] = {};
	struct release201 r[2] = {};
	DECLARE_COMPLETION_ONSTACK(done);
	DEFINE_MUTEX(lock);
	unsigned int i;
	bool masked, pending;
	int ret;

	if (!cpu_online(0) || !cpu_online(1))
		return -ENODEV;
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, 0, "fleur-pair", &done);
	if (ret)
		return ret;
	change200(irq, &h[HIF200], 1, true);
	change200(irq, &h[RESET200], 1, true);
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (ret)
		goto out;
	/* Оба потока должны дойти до общей секции до допуска первого. */
	mutex_lock(&lock);
	for (i = 0; i < ARRAY_SIZE(r); i++) {
		r[i].irq = irq;
		r[i].hold = &h[HIF200];
		r[i].lock = &lock;
		init_completion(&r[i].ready);
		INIT_WORK_ONSTACK(&r[i].work, worker201);
		if (!queue_work_on(i, system_wq, &r[i].work))
			ret = -EIO;
	}
	for (i = 0; i < ARRAY_SIZE(r); i++)
		if (!wait_for_completion_timeout(&r[i].ready, HZ))
			ret = -ETIMEDOUT;
	mutex_unlock(&lock);
	/* Даже при тайм-ауте не оставляем ссылок на стек и номер IRQ. */
	for (i = 0; i < ARRAY_SIZE(r); i++) {
		flush_work(&r[i].work);
		destroy_work_on_stack(&r[i].work);
	}
	if (ret)
		goto out;
	ret = -EIO;
	if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending))
		goto out;
	printk(KERN_INFO "V201_PAIR %u %u %u %u %u\n", r[0].cpu != r[1].cpu,
	       r[0].accepted + r[1].accepted, masked, pending, completion_done(&done));
	if (!change200(irq, &h[RESET200], 1, false) ||
	    !wait_for_completion_timeout(&done, HZ))
		goto out;
	synchronize_irq(irq);
	printk(KERN_INFO "V201_DONE %u %u %u\n", h[HIF200].held, h[RESET200].held,
	       completion_done(&done));
	ret = 0;
out:
	for (i = 0; i < OWNERS200; i++)
		if (h[i].held)
			change200(irq, &h[i], 1, false);
	free_irq(irq, &done);
	return ret;
}
