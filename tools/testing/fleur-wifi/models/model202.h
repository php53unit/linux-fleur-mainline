static int cycle202(unsigned int irq, bool disable)
{
	struct hold200 h = {};
	DECLARE_COMPLETION_ONSTACK(done);
	DEFINE_MUTEX(lock);
	struct release201 r = { .irq = irq, .hold = &h, .lock = &lock };
	bool queued, masked, pending;
	int ret;

	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, 0, "fleur-stop", &done);
	if (ret)
		return ret;
	change200(irq, &h, 1, true);
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (ret)
		goto out;
	init_completion(&r.ready);
	INIT_WORK_ONSTACK(&r.work, worker201);
	mutex_lock(&lock);
	if (!schedule_work(&r.work) || !wait_for_completion_timeout(&r.ready, HZ))
		ret = -ETIMEDOUT;
	r.stopping = true;
	/* Ожидание под mutex заблокировало бы уже запущенного работника. */
	mutex_unlock(&lock);
	if (disable)
		disable_work_sync(&r.work);
	else
		cancel_work_sync(&r.work);
	/* Поздняя попытка допустима только пока объект ещё существует. */
	queued = schedule_work(&r.work);
	flush_work(&r.work);
	destroy_work_on_stack(&r.work);
	if (ret)
		goto out;
	ret = -EIO;
	if (r.accepted || !h.held || completion_done(&done) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending))
		goto out;
	printk(KERN_INFO "V202_STOP %u %u %u %u %u\n", disable, queued,
	       r.runs, masked, pending);
	/* Очистка только для выделенной виртуальной линии без второго владельца. */
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, false);
out:
	if (h.held)
		change200(irq, &h, 1, false);
	free_irq(irq, &done);
	return ret || completion_done(&done) ? -EIO : 0;
}
