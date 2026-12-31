#include <linux/mutex.h>
#include <linux/workqueue.h>

static DEFINE_MUTEX(lock125);
static u32 mode125, seen125, releases125, entered125, bypass125;
static bool acquired125;

static int acquire125(void)
{
	/* Отказ имитируем без отправки сигнала процессу загрузки модуля. */
	return mode125 == 1 ? -EINTR : mutex_lock_killable(&lock125);
}

static void release125(void)
{
	releases125++;
	mutex_unlock(&lock125);
}

static bool off125(void)
{
	seen125++;
	return mode125 == 2;
}

static void contender125(struct work_struct *work)
{
	/* Второй контекст не ждёт владельца, иначе flush_work зависнет. */
	acquired125 = mutex_trylock(&lock125);
	if (acquired125)
		mutex_unlock(&lock125);
	if (mode125 == 4)
		bypass125++;
}
static DECLARE_WORK(work125, contender125);

static int dump125(u32 id)
{
	entered125 = id + 1;
	if (!schedule_work(&work125))
		return -EBUSY;
	flush_work(&work125);
	return mode125 == 3 ? -EIO : 0;
}
#include "extract125.h"

#include <linux/completion.h>

/* Две очереди гостя воспроизводят границы сериализации, без MMIO. */
static DECLARE_COMPLETION(start125);
static DECLARE_COMPLETION(end125);
static atomic_t order125 = ATOMIC_INIT(0);

static void first125(struct work_struct *work)
{
	atomic_set(&order125, 1);
	complete(&start125);
	if (!wait_for_completion_timeout(&end125, 5 * HZ))
		atomic_set(&order125, -1);
}
static void other125(struct work_struct *work)
{
	atomic_cmpxchg(&order125, 1, 2);
}
static void next125(struct work_struct *work)
{
	if (atomic_cmpxchg(&order125, 2, 3) != 2)
		atomic_set(&order125, -1);
}
static DECLARE_WORK(first_job125, first125);
static DECLARE_WORK(next_job125, next125);
static DECLARE_WORK(other_job125, other125);

static int queues125(void)
{
	struct workqueue_struct *q = alloc_ordered_workqueue("wmt125", 0);
	bool ready;

	if (!q)
		return -ENOMEM;
	queue_work(q, &first_job125);
	queue_work(q, &next_job125);
	ready = wait_for_completion_timeout(&start125, 5 * HZ) != 0;
	if (ready) {
		schedule_work(&other_job125);
		flush_work(&other_job125);
		ready = atomic_read(&order125) == 2;
	}
	/* Даже при тайм-ауте не оставляем работ после выгрузки. */
	complete(&end125);
	destroy_workqueue(q);
	if (!ready || atomic_read(&order125) != 3)
		return -EIO;
	printk(KERN_INFO "V125_QUEUE first other next\n");
	return 0;
}

static int run125(void)
{
	static int (*const fn[])(void) = {wrapper125_0,wrapper125_1,wrapper125_2,
					     wrapper125_3,wrapper125_4};
	u32 i;

	for (i = 0; i < ARRAY_SIZE(fn); i++)
		for (mode125 = 0; mode125 < 5; mode125++) {
			int rc;

			seen125 = releases125 = entered125 = bypass125 = 0;
			acquired125 = false;
			rc = fn[i]();
			if (!mutex_trylock(&lock125))
				return -EIO;
			mutex_unlock(&lock125);
			printk(KERN_INFO "V125_ROW %u %u %d %u %u %u %u %u\n",
			       i,mode125,rc,seen125,entered125,releases125,acquired125,bypass125);
		}
	return queues125();
}
