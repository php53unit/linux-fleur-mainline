/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * MT6781. Порт STP L1/L5 из MediaTek stp_chrdev_gps{,2}.c для владельца
 * BTIF miel. Номера задач и ABI проверяет stock.py по исходникам MiCode.
 * Только bt411_worker обращается к FIFO и меняет нумерацию STP.
 */
#include <linux/completion.h>
#include <linux/kfifo.h>
#include <linux/miscdevice.h>
#include <linux/poll.h>
#include <linux/pinctrl/consumer.h>
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/pm_wakeup.h>

#define GPS412_MTU 2048
#define GPS412_RX 32768
struct gps412_port {
	struct miscdevice misc;
	struct mutex reader;
	struct wakeup_source *wake;
	wait_queue_head_t readq;
	DECLARE_KFIFO(rx, u8, GPS412_RX);
	struct pinctrl_state *dsp, *off;
	struct pinctrl *pins;
	struct platform_device *pins_dev;
	u8 type;
	bool opened, active, overflow, rejected;
};

static struct gps412_port gps412_ports[] = {
	{ .type = 2, .misc.name = "stpgps" },
	{ .type = 6, .misc.name = "stpgps2" },
};

enum gps412_phase { GPS412_IDLE, GPS412_TX, GPS412_EVENT, GPS412_ACK };
static struct {
	struct mutex submit, lock;
	struct completion done;
	struct gps412_port *port;
	enum gps412_phase phase;
	unsigned int len;
	u8 data[GPS412_MTU], type;
	int result;
	bool offline;
} gps412;
/* Сохраняем только номер чипа и счётчики L1. Адреса, координаты и
 * пользовательские буферы в sysfs не передаются. */
static u16 gps420_adie;
static u32 hw421, fw421;
static atomic_t calls421, refused421, overflow421;

static int gps421_read(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "hw=%04x fw=%04x calls=%08x refused=%08x overflow=%d\n",
			  hw421, fw421, atomic_read(&calls421), atomic_read(&refused421),
			  atomic_read(&overflow421));
}

static const struct kernel_param_ops gps421_ops = { .get = gps421_read };
module_param_cb(gps421_l1, &gps421_ops, NULL, 0400);

/* Не публикуем PID, UID и содержимое пакетов. Можно отличить второй
 * open от молчащего потока уже открытого приёмника. */
static atomic_t busy422, opened422;

static int gps422_read(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "opened=%d busy=%d\n",
			  atomic_read(&opened422), atomic_read(&busy422));
}

static const struct kernel_param_ops gps422_ops = { .get = gps422_read };
module_param_cb(gps422_l1, &gps422_ops, NULL, 0400);

static atomic_t opens420, tx420, rx420, read420, unknown420;

static int gps420_read(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "adie=%04x opens=%d tx=%d rx=%d read=%d unsupported=%d\n",
			  gps420_adie, atomic_read(&opens420), atomic_read(&tx420),
			  atomic_read(&rx420), atomic_read(&read420), atomic_read(&unknown420));
}

static const struct kernel_param_ops gps420_ops = { .get = gps420_read };
module_param_cb(gps420_l1, &gps420_ops, NULL, 0400);

static char gps412_status[48] = "absent";
module_param_string(gps412_state, gps412_status, sizeof(gps412_status), 0400);

/* Только заголовок ожидаемого WMT. Полезная нагрузка GPS и прочих
 * сообщений не сохраняется. Закрытие L1 не затирает причину отказа L5. */
static struct {
	int kind, opcode, size, status;
	unsigned int bytes, on, ack;
} gps416[2];

static int gps416_read(char *buf, const struct kernel_param *kp)
{
	typeof(gps416[0]) d;

	spin_lock(&diag413_lock);
	d = *(typeof(gps416[0]) *)kp->arg;
	spin_unlock(&diag413_lock);
	return sysfs_emit(buf, "on=%u bytes=%u ack=%u type=%d op=%d size=%d status=%d\n",
			  d.on, d.bytes, d.ack, d.kind, d.opcode, d.size, d.status);
}

static const struct kernel_param_ops gps416_ops = { .get = gps416_read };
module_param_cb(gps416_l1, &gps416_ops, &gps416[0], 0400);
module_param_cb(gps416_l5, &gps416_ops, &gps416[1], 0400);

static void gps412_finish(int result)
{
	lockdep_assert_held(&gps412.lock);
	gps412.result = result;
	gps412.phase = GPS412_IDLE;
	gps412.port = NULL;
	complete(&gps412.done);
}

static void gps412_fault(int ret)
{
	unsigned int i;

	lockdep_assert_held(&gps412.lock);
	gps_error413(ret);
	WRITE_ONCE(gps412.offline, true);
	scnprintf(gps412_status, sizeof(gps412_status), "blocked:%d", ret);
	if (gps412.phase != GPS412_IDLE)
		gps412_finish(ret);
	for (i = 0; i < ARRAY_SIZE(gps412_ports); ++i)
		wake_up_interruptible(&gps412_ports[i].readq);
}

/* Отложенный FUNC_CTRL не содержит номера функции. После потери ответа
 * нельзя приписать запоздалый пакет следующему запросу L1 или L5. */
static int gps412_submit(struct gps412_port *p, u8 type, const u8 *data, size_t len)
{
	int ret;

	lockdep_assert_held(&gps412.submit);
	if (!len || len > sizeof(gps412.data))
		return -EMSGSIZE;
	mutex_lock(&gps412.lock);
	if (gps412.offline || READ_ONCE(bt411.failed)) {
		mutex_unlock(&gps412.lock);
		return -EIO;
	}
	reinit_completion(&gps412.done);
	memcpy(gps412.data, data, len);
	gps412.type = type;
	gps412.len = len;
	gps412.port = p;
	gps412.phase = GPS412_TX;
	mutex_unlock(&gps412.lock);
	wait_for_completion_timeout(&gps412.done, msecs_to_jiffies(3500));
	mutex_lock(&gps412.lock);
	if (gps412.phase != GPS412_IDLE)
		gps412_fault(-ETIMEDOUT);
	ret = gps412.result;
	mutex_unlock(&gps412.lock);
	return ret;
}

static int gps412_tx(struct bt411 *b)
{
	int ret = 0;

	if (READ_ONCE(gps412.phase) == GPS412_IDLE)
		return 0;
	mutex_lock(&gps412.lock);
	if (gps412.phase == GPS412_ACK && !b->waiting)
		gps412_finish(0);
	if (gps412.phase == GPS412_TX && !b->waiting) {
		ret = bt411_send_stp(b, gps412.type, gps412.data, gps412.len);
		if (ret)
			gps412_fault(ret);
		else
			gps412.phase = gps412.type == 4 ? GPS412_EVENT : GPS412_ACK;
	}
	mutex_unlock(&gps412.lock);
	return ret;
}

static void gps412_rx(struct bt411 *b, unsigned int type, unsigned int len)
{
	struct gps412_port *p;
	static const u8 evt[] = { 2, 6, 1, 0, 0 };

	mutex_lock(&gps412.lock);
	if (gps412.offline)
		goto out;
	if (type == 4) {
		if (gps412.phase != GPS412_EVENT)
			goto out;
		p = gps412.port;
		spin_lock(&diag413_lock);
		gps416[p->type == 6] = (typeof(gps416[0])) {
			.on = gps412.data[5], .bytes = len, .ack = !b->waiting,
			.kind = len ? (int)b->rx[0] : -1,
			.opcode = len >= 2 ? (int)b->rx[1] : -1,
			.size = len >= 4 ? (int)get_unaligned_le16(b->rx + 2) : -1,
			.status = len == 5 && !memcmp(b->rx, evt, 4) ? (int)b->rx[4] : -1,
		};
		spin_unlock(&diag413_lock);
		if (b->waiting || len != sizeof(evt) || memcmp(b->rx, evt, 4)) {
			gps412_fault(-EPROTO);
			goto out;
		}
		if (b->rx[4]) {
			/* Только полный отрицательный ответ на новый запуск L5.
			 * Не повторяем FUNC_CTRL. Уже открытый L1 можно закрыть. */
			if (p->type == 6 && gps412.data[5] && !p->active) {
				p->rejected = true;
				gps412_finish(-EREMOTEIO);
			} else {
				gps412_fault(-EPROTO);
			}
			goto out;
		}
		WRITE_ONCE(p->active, !!gps412.data[5]);
		scnprintf(gps412_status, sizeof(gps412_status), "l1=%u,l5=%u",
			  gps412_ports[0].active, gps412_ports[1].active);
		gps412_finish(0);
		goto out;
	}
	p = &gps412_ports[type == 6];
	if (!p->active || p->overflow)
		goto out;
	if (len > kfifo_avail(&p->rx)) {
		if (type == 2)
			atomic_inc(&overflow421);
		WRITE_ONCE(p->overflow, true);
	} else {
		kfifo_in(&p->rx, b->rx, len);
		if (type == 2)
			atomic_add(len, &rx420);
	}
	wake_up_interruptible(&p->readq);
out:
	mutex_unlock(&gps412.lock);
}

#ifdef GPS412_MODEL
static int gps412_pin(struct gps412_port *p, bool on)
{
	return mock_pin412(p->type, on);
}
#else
/* DT предоставляет pinctrl без platform-совместимого узла. Используем
 * только подготовленные состояния DSP/disable, без принудительного HIGH. */
static int gps412_pin(struct gps412_port *p, bool on)
{
	const char *name;
	struct device_node *np;
	struct pinctrl *pin;
	struct platform_device *dev;
	bool l5 = p->type == 6;
	int ret;

	if (!p->pins) {
		np = of_find_node_by_path("/gps@18c00000");
		if (!of_device_is_available(np)) {
			of_node_put(np);
			return -ENODEV;
		}
		dev = platform_device_alloc("miel-gnss", PLATFORM_DEVID_NONE);
		if (!dev) {
			of_node_put(np);
			return -ENOMEM;
		}
		dev->dev.of_node = np;
		ret = dev_set_name(&dev->dev, "miel-gnss-%u", p->type);
		if (ret)
			goto put;
		pin = pinctrl_get(&dev->dev);
		if (IS_ERR(pin)) {
			ret = PTR_ERR(pin);
			goto put;
		}
		name = l5 ? "gps_l5_lna_dsp_ctrl" : "gps_l1_lna_dsp_ctrl";
		p->dsp = pinctrl_lookup_state(pin, name);
		name = l5 ? "gps_l5_lna_disable" : "gps_l1_lna_disable";
		p->off = pinctrl_lookup_state(pin, name);
		if (IS_ERR(p->dsp) || IS_ERR(p->off)) {
			pinctrl_put(pin);
			ret = -ENODEV;
			goto put;
		}
		p->pins_dev = dev;
		p->pins = pin;
	}
	return pinctrl_select_state(p->pins, on ? p->dsp : p->off);
put:
	platform_device_put(dev);
	return ret;
}
#endif

static int gps412_power(struct gps412_port *p, bool on)
{
	const u8 cmd[] = { 1, 6, 2, 0, p->type, on };
	struct miel_supply s;
	int ret;

	if (READ_ONCE(gps412.offline))
		return -EIO;
	if (on) {
		if (p->rejected)
			return -EREMOTEIO;
		ret = miel_pwrap_snapshot(&s);
		if (ret)
			return ret;
		if (!(s.request.vcn28 & 1) || (s.status28 & 3) != 3 ||
		    !(s.request.vcn18 & 1) || (s.status18 & 3) != 3)
			return -EACCES;
#ifndef GPS412_MODEL
		if (!owner407.retained || !owner407.pdev ||
		    !device_is_bound(&owner407.pdev->dev))
			return -ENODEV;
#endif
		ret = gps412_pin(p, true);
		if (ret)
			return ret;
	}
	ret = gps412_submit(p, 4, cmd, sizeof(cmd));
	/* Без подтверждённого OFF оставляем общие ресурсы владельцу. */
	if (ret == -EREMOTEIO && on && p->rejected) {
		int rollback = gps412_pin(p, false);

		if (rollback) {
			mutex_lock(&gps412.lock);
			gps412_fault(rollback);
			mutex_unlock(&gps412.lock);
			return rollback;
		}
	}
	if (!ret && !on) {
		ret = gps412_pin(p, false);
		if (ret) {
			mutex_lock(&gps412.lock);
			gps412_fault(ret);
			mutex_unlock(&gps412.lock);
		}
	}
	return ret;
}

static int gps412_open(struct inode *inode, struct file *file)
{
	struct gps412_port *p = container_of(file->private_data, struct gps412_port, misc);
	int ret;

	if (mutex_lock_interruptible(&gps412.submit))
		return -ERESTARTSYS;
	if (p->opened || p->active) {
		if (p->type == 2)
			atomic_inc(&busy422);
		ret = -EBUSY;
		goto out;
	}
	mutex_lock(&gps412.lock);
	kfifo_reset(&p->rx);
	p->overflow = false;
	mutex_unlock(&gps412.lock);
	ret = gps412_power(p, true);
	if (!ret) {
		p->opened = true;
		__pm_stay_awake(p->wake);
		file->private_data = p;
		ret = stream_open(inode, file);
		if (!ret && p->type == 2) {
			atomic_set(&opened422, 1);
			atomic_inc(&opens420);
		}
	}
out:
	mutex_unlock(&gps412.submit);
	return ret;
}

static int gps412_close(struct inode *inode, struct file *file)
{
	struct gps412_port *p = file->private_data;
	int ret;

	mutex_lock(&gps412.submit);
	ret = gps412_power(p, false);
	p->opened = false;
	if (p->type == 2)
		atomic_set(&opened422, 0);
	__pm_relax(p->wake);
	mutex_unlock(&gps412.submit);
	return ret;
}

static __poll_t gps412_poll(struct file *file, poll_table *wait)
{
	struct gps412_port *p = file->private_data;

	poll_wait(file, &p->readq, wait);
	if (READ_ONCE(gps412.offline) || READ_ONCE(p->overflow))
		return EPOLLERR;
	return kfifo_is_empty(&p->rx) ? 0 : EPOLLIN | EPOLLRDNORM;
}

static ssize_t gps412_read(struct file *file, char __user *buf, size_t count, loff_t *pos)
{
	struct gps412_port *p = file->private_data;
	unsigned int copied;
	int ret;

	if (!count)
		return 0;
	if (mutex_lock_interruptible(&p->reader))
		return -ERESTARTSYS;
	if (file->f_flags & O_NONBLOCK && !gps412_poll(file, NULL)) {
		ret = -EAGAIN;
		goto out;
	}
	ret = wait_event_interruptible(p->readq, gps412_poll(file, NULL));
	if (!ret) {
		if (READ_ONCE(gps412.offline) || READ_ONCE(p->overflow))
			ret = -EIO;
		else {
			ret = kfifo_to_user(&p->rx, buf, min_t(size_t, count, GPS412_MTU), &copied);
			if (!ret)
				ret = copied;
		}
	}
out:
	if (ret > 0 && p->type == 2)
		atomic_add(ret, &read420);
	mutex_unlock(&p->reader);
	return ret;
}

static ssize_t gps412_write(struct file *file, const char __user *buf, size_t n, loff_t *pos)
{
	struct gps412_port *p = file->private_data;
	u8 *data;
	int ret;

	if (!n)
		return 0;
	n = min_t(size_t, n, GPS412_MTU);
	data = memdup_user(buf, n);
	if (IS_ERR(data))
		return PTR_ERR(data);
	if (mutex_lock_interruptible(&gps412.submit)) {
		kfree(data);
		return -ERESTARTSYS;
	}
	ret = gps412_submit(p, p->type, data, n);
	mutex_unlock(&gps412.submit);
	kfree(data);
	if (!ret && p->type == 2)
		atomic_add(n, &tx420);
	return ret ? ret : (ssize_t)n;
}

static long gps412_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct gps412_port *p = file->private_data;

	if (READ_ONCE(gps412.offline))
		return -EIO;
	/* Бит 31 объединяет все номера за пределами известного ABI. */
	if (p->type == 2)
		atomic_or(BIT(min(cmd, 31U)), &calls421);
	switch (cmd) {
	case 7: return put_user(hw421, (u32 __user *)arg);
	case 8: return put_user(fw421, (u32 __user *)arg);
	case 11: return 1; /* co_clock_flag из WMT_SOC.cfg */
	case 13: return 0; /* исправный сеанс WMT */
	case 14: __pm_stay_awake(p->wake); return 0;
	case 15: __pm_relax(p->wake); return 0;
	case 16: return put_user(0, (int __user *)arg); /* wmt_gps_lna_pin */
	default:
		if (p->type == 2) {
			atomic_or(BIT(min(cmd, 31U)), &refused421);
			atomic_set(&unknown420, cmd);
		}
		return -ENOTTY;
	}
}

static const struct file_operations gps412_fops = {
	.owner = THIS_MODULE,
	.open = gps412_open, .release = gps412_close,
	.read = gps412_read, .write = gps412_write, .poll = gps412_poll,
	.unlocked_ioctl = gps412_ioctl,
};

static void gps412_init(void)
{
	unsigned int i;

	mutex_init(&gps412.lock);
	mutex_init(&gps412.submit);
	init_completion(&gps412.done);
	for (i = 0; i < ARRAY_SIZE(gps412_ports); i++) {
		struct gps412_port *p = &gps412_ports[i];

		mutex_init(&p->reader);
		init_waitqueue_head(&p->readq);
		INIT_KFIFO(p->rx);
		p->misc.minor = MISC_DYNAMIC_MINOR;
		p->misc.mode = 0600;
		p->misc.fops = &gps412_fops;
	}
}

static void gps412_unregister(void)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(gps412_ports); ++i) {
		struct gps412_port *p = &gps412_ports[i];

		if (p->wake) {
			misc_deregister(&p->misc);
			wakeup_source_unregister(p->wake);
			p->wake = NULL;
		}
	}
}

static int gps412_register(void)
{
	unsigned int i;
	int ret;

#ifndef GPS412_MODEL
	const struct conn_result *result = owner407.start.ctx;

	/* Новую выдачу резерва после блокировки не запрашиваем. */
	if (!owner407.gps_checked || !owner407.retained || !result)
		return -EACCES;
	/* Результат обнаружения доступен до выхода из conn405_init.
	 * Не сохраняем указатель на его стек. */
	gps420_adie = result->adie;
	hw421 = result->chip_hw;
	fw421 = result->chip_fw;
#else
	gps420_adie = mock_adie420;
	/* Разные значения позволяют тесту выявить перестановку команд. */
	hw421 = 0x8a00;
	fw421 = 0x8a01;
#endif
	mutex_lock(&gps412.submit);
	for (i = 0; i < ARRAY_SIZE(gps412_ports); ++i) {
		struct gps412_port *p = &gps412_ports[i];

		/* Штатный mnld на MT6631 выбирает L1Only. Не регистрируем
		 * второй порт и не посылаем FUNC_CTRL 6 на этой плате. */
		if (gps420_adie == 0x6631 && p->type == 6)
			continue;
		p->wake = wakeup_source_register(NULL, p->misc.name);
		if (!p->wake) {
			ret = -ENOMEM;
			goto fail;
		}
		ret = misc_register(&p->misc);
		if (ret) {
			wakeup_source_unregister(p->wake);
			p->wake = NULL;
			goto fail;
		}
	}
	strscpy(gps412_status, "ready");
	mutex_unlock(&gps412.submit);
	return 0;
fail:
	WRITE_ONCE(gps412.offline, true);
	mutex_unlock(&gps412.submit);
	gps412_unregister();
	return ret;
}

