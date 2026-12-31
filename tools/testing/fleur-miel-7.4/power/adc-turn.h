/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/kthread.h>

/* Клиенты sysfs не должны удерживать WACS2, пока их планировщик или
 * контейнер ждёт процессор. Один поток с тем же низким приоритетом FIFO,
 * что у наблюдателя линзы. На каждое чтение — один штатный запрос. */
static struct kthread_worker *adc_worker;

static int start_adc_worker(void)
{
	adc_worker = kthread_create_worker(0, "miel-adc-io");
	if (IS_ERR(adc_worker))
		return PTR_ERR(adc_worker);
	sched_set_fifo_low(adc_worker->task);
	wake_up_process(adc_worker->task);
	return 0;
}

static void stop_adc_worker(void *unused)
{
	kthread_destroy_worker(adc_worker);
}

enum adc_kind { ADC_SAMPLE, ADC_GAUGE, ADC_RAIL };

struct adc_request {
	struct kthread_work work;
	enum adc_kind kind;
	unsigned int arg;
	u16 *lo, *hi;
	int rc;
};

static void do_adc_request(struct kthread_work *work)
{
	struct adc_request *r = container_of(work, struct adc_request, work);

	switch (r->kind) {
	case ADC_SAMPLE:
		r->rc = miel_pwrap_sample(r->arg, r->lo);
		break;
	case ADC_GAUGE:
		r->rc = miel_pwrap_gauge(r->arg, r->lo, r->hi);
		break;
	case ADC_RAIL:
		r->rc = miel_pwrap_rail(r->arg, r->lo);
		break;
	}
	/* Контроллер уже освобождён. Следующей заявке на датчик даём
	 * ход после паузы, в том числе при ошибке предыдущего чтения. */
	usleep_range(220, 300);
}

static int adc_read_sync(enum adc_kind kind, unsigned int arg, u16 *lo, u16 *hi)
{
	struct adc_request r = { .kind = kind, .arg = arg, .lo = lo, .hi = hi,
				 .rc = -EINVAL };

	kthread_init_work(&r.work, do_adc_request);
	if (!kthread_queue_work(adc_worker, &r.work))
		return -EBUSY;
	/* Запрос и выходные буферы находятся на стеке вызывающего потока. */
	kthread_flush_work(&r.work);
	return r.rc;
}

static int sample_turn(unsigned int ch, u16 *raw)
{
	return adc_read_sync(ADC_SAMPLE, ch, raw, NULL);
}

static int gauge_turn(bool car, u16 *lo, u16 *hi)
{
	return adc_read_sync(ADC_GAUGE, car, lo, hi);
}

static int rail_turn(unsigned int id, u16 *code)
{
	return adc_read_sync(ADC_RAIL, id, code, NULL);
}
