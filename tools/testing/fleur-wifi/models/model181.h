#include <linux/interrupt.h>
#include <linux/irq.h>

struct wake181 {
	u32 on, off;
	bool reject;
	bool reject_off;
};

static int set_wake181(struct irq_data *data, unsigned int on)
{
	struct wake181 *w = irq_data_get_irq_chip_data(data);

	if (!on) {
		w->off++;
		return w->reject_off ? -EIO : 0;
	}
	w->on++;
	return w->reject ? -EINVAL : 0;
}

/* У дескриптора нет физической линии и нет источника прерываний. */
static void mask181(struct irq_data *data) {}
static irqreturn_t handler181(int irq, void *cookie)
{
	return IRQ_NONE;
}

static const struct irq_chip chip181 = {
	.name = "fleur-lab",
	.irq_mask = mask181,
	.irq_unmask = mask181,
	.irq_set_wake = set_wake181,
};

static int cycle181(u32 mode)
{
	struct wake181 w = {};
	int irq = irq_alloc_desc(NUMA_NO_NODE);
	int ret = 0, refs = 0;
	u32 pass;

	if (irq < 0)
		return irq;
	irq_set_chip_data(irq, &w);
	irq_set_chip_and_handler(irq, &chip181, handle_simple_irq);
	irq_clear_status_flags(irq, IRQ_NOREQUEST);
	for (pass = 0; pass < 2; pass++) {
		int result;

		ret = request_irq(irq, handler181, IRQF_SHARED, "fleur-lab", &w);
		if (ret)
			break;
		w.reject = mode & BIT(pass);
		result = enable_irq_wake(irq);
		if (!result) {
			refs++;
			if (pass || (mode & 4)) {
				ret = disable_irq_wake(irq);
				if (!ret)
					refs--;
			}
		}
		synchronize_irq(irq);
		free_irq(irq, &w);
		printk(KERN_INFO "V181_WAKE %u %u %d %u %u %u\n", mode, pass, result,
		       w.on, w.off, irqd_is_wakeup_set(irq_get_irq_data(irq)));
		if (ret)
			break;
	}
	/* Возвращаем только успешно полученные ссылки, включая оставленную
	 * первым проходом для наблюдения после повторной регистрации. */
	while (refs > 0) {
		if (disable_irq_wake(irq)) {
			ret = -EIO;
			break;
		}
		refs--;
	}
	if (irqd_is_wakeup_set(irq_get_irq_data(irq)))
		ret = -EIO;
	irq_set_chip_and_handler(irq, NULL, NULL);
	irq_set_chip_data(irq, NULL);
	irq_free_desc(irq);
	return ret;
}

static int run181(void)
{
	u32 mode;

	for (mode = 0; mode < 8; mode++) {
		int ret = cycle181(mode);

		if (ret)
			return ret;
	}
	return 0;
}
