// SPDX-License-Identifier: GPL-2.0-only
/* MT6781 TinySys v01. Только переданный LK экземпляр, без загрузки
 * прошивки с диска. Не привязываться к работающему SCP. */
#include <linux/module.h>
#include <linux/of_address.h>
#include <linux/of_gpio.h>
#include <linux/of_reserved_mem.h>
#include <linux/gpio/consumer.h>
#include <linux/arm-smccc.h>
#include <linux/clk.h>
#include <linux/interrupt.h>
#include <linux/iopoll.h>
#include <linux/platform_device.h>
#include <linux/sizes.h>
#include "ufs-a.h"
#include "imu449.h"

/* LK меняет статус именно этого узла на четыре байта без NUL.
 * OF 6.18 отвергает такую строку. Состояния disabled и fail не исправляем. */
static struct of_changeset lk_changes;
static bool lk_applied;

static int tiny_lk_status(void)
{
	struct device_node *node __free(device_node) = of_find_node_by_path("/scp@10500000");
	const void *s;
	int len, ret;

	if (!node || !of_device_is_compatible(node, "mediatek,scp"))
		return -ENODEV;
	s = of_get_property(node, "status", &len);
	if (!s)
		return -EINVAL;
	if (len == 5 && !memcmp(s, "okay", 5))
		return 0;
	if (len != 4 || memcmp(s, "okay", 4))
		return -EPERM;
	if (of_node_check_flag(node, OF_POPULATED))
		return -EBUSY;
	of_changeset_init(&lk_changes);
	ret = of_changeset_update_prop_string(&lk_changes, node, "status", "okay");
	if (!ret)
		ret = of_changeset_apply(&lk_changes);
	if (ret) {
		of_changeset_destroy(&lk_changes);
		return ret;
	}
	lk_applied = true;
	pr_info("tiny449: repaired LK status in RAM\n");
	return 0;
}

static int tiny_lk_restore(void)
{
	int ret;

	if (!lk_applied)
		return 0;
	ret = of_changeset_revert(&lk_changes);
	if (!ret) {
		lk_applied = false;
		of_changeset_destroy(&lk_changes);
	}
	return ret;
}

#ifndef IMU_VIRT
extern int miel_scp_clk_split449(unsigned int command);
extern int miel_scp_power449(bool enable, bool others);

static bool start;
module_param(start, bool, 0400);

#endif
struct tiny {
	struct imu_state imu;
	struct scp415_state state;
	struct scp415_map map;
	void __iomem *tcm, *cfg, *ring;
	struct completion ready, init, reply;
	u8 response[272];
	u32 length, waiting;
	bool configured;
	bool light_busy, light_blocked, light_tried, bu27030nuc;
	int light_direct;
	unsigned long light_next;
	int error;
};
static const char *stage = "bind";

#ifndef IMU_VIRT
static int tiny_memory(struct tiny *t)
{
	struct device_node *node, *res;
	struct reserved_mem *rm;
	struct resource r;
	int n = 0, err = 0;

	res = of_find_node_by_path("/reserved-memory");
	if (!res)
		return -ENODEV;
	for_each_child_of_node_scoped(res, child) {
		const char *s = kbasename(child->full_name);

		if (strncmp(s, "mblock-", 7) || strlen(s) < 21 || strcmp(s + strlen(s) - 13, "-SCP-reserved"))
			continue;
		if (++n != 1 || !of_device_is_available(child) ||
		    !of_property_read_bool(child, "no-map") ||
		    of_property_read_bool(child, "reusable") ||
		    of_address_to_resource(child, 0, &r)) {
			err = -EINVAL;
			break;
		}
		t->map.lk = r.start;
		t->map.lk_size = resource_size(&r);
		t->map.lk_nomap = true;
	}
	of_node_put(res);
	if (err)
		return err;
	node = of_find_node_by_path("/reserved-memory/reserve-memory-scp_share");
	if (!node)
		return -ENOENT;
	rm = of_reserved_mem_lookup(node);
	t->map.share_nomap = of_device_is_available(node) &&
		of_property_read_bool(node, "no-map") && !of_property_read_bool(node, "reusable");
	if (rm) {
		t->map.share = rm->base;
		t->map.share_size = rm->size;
		/* Fleur без VOW. SENS_MEM_ID первый в scp_reservedmem_define.h. */
		t->map.sens = rm->base;
	}
	of_node_put(node);
	pr_info("tiny449: lk=%llx/%llx share=%llx/%llx no-map=%d/%d\n",
		t->map.lk, t->map.lk_size, t->map.share, t->map.share_size,
		t->map.lk_nomap, t->map.share_nomap);
	return imu_layout(&t->map);
}

static int tiny_smc(u32 fn, u32 a, u32 b, u32 c)
{
	struct arm_smccc_res res;

	arm_smccc_smc(fn, a, b, c, 0, 0, 0, 0, &res);
	return res.a0 ? -EIO : 0;
}

/* Регион 7, 64 КиБ на страницу. Первое применение только из нулевого
 * состояния. Любая занятость или частичная настройка останавливает запуск. */
static int tiny_check(const u32 expected[4])
{
	int pass, i;
	struct arm_smccc_res res;

	for (pass = 0; pass < 2; ++pass) {
		for (i = 0; i < 4; ++i) {
			u32 offset = (i + 1) * 0x100;

			arm_smccc_smc(0xc2000261, offset + 31 * 4, 0, 0, 0, 0, 0, 0, &res);
			if (res.a0 != (i == 1 ? 0x3ffff : 0))
				return -EIO;
			arm_smccc_smc(0xc2000261, offset + 7 * 4, 0, 0, 0, 0, 0, 0, &res);
			if (res.a0 != expected[i])
				return -EACCES;
		}
	}
	return 0;
}

static int tiny_protect(struct tiny *t, bool apply)
{
	struct arm_smccc_res res;
	u32 sa = t->map.share >> 16, ea = (t->map.share + t->map.share_size - 1) >> 16;
	u32 initial[4] = {};
	/* Доступ у D0 и D3. Группа 1 программируется до группы 0. */
	u32 actual[4] = { sa - 0x4000, ea - 0x4000, 0xb6d168, 0xb6db6d };
	int g, err;

	if (!tiny_check(actual))
		return 0;
	err = tiny_check(initial);
	if (err || !apply)
		return err;
	for (g = 1; g >= 0; --g) {
		arm_smccc_smc(0xc200050b, 0, (7 << 24) | sa, (g << 24) | ea,
			      actual[2 + g], 0, 0, 0, &res);
		if (res.a0)
			return -EIO;
		initial[0] = actual[0];
		initial[1] = actual[1];
		initial[2 + g] = actual[2 + g];
		err = tiny_check(initial);
		if (err)
			return err;
	}
	return tiny_check(actual);
}

#endif
static int tiny_fifo(struct tiny *t, u32 wp)
{
	struct nano_sample batch[IMU_COUNT];
	u32 rp = readl(t->ring), size = readl(t->ring + 8);
	int ret = imu_bounds(rp, wp, size);

	if (ret)
		return ret;
	if (wp == size)
		wp = 0;
	if (rp == size)
		rp = 0;
	scoped_guard(spinlock_irqsave, &t->imu.lock)
		memcpy(batch, t->imu.sample, sizeof(batch));
	while (rp != wp) {
		u8 rec[44];

		memcpy_fromio(rec, t->ring + 16 + rp, sizeof(rec));
		ret = imu_accept(batch, rec);
		if (ret)
			return ret;
		rp += sizeof(rec);
		if (rp == size)
			rp = 0;
	}
	imu_publish(&t->imu, batch);
	writel(wp, t->ring);
	return 0;
}

static int tiny_rx(struct tiny *t, const u8 *slot)
{
	u32 id = get_unaligned_le32(slot), n = get_unaligned_le32(slot + 4);
	const u8 *m = slot + SCP422_HEADER;
	int ret;

	if (n > sizeof(t->response) || id >= 35)
		return -EMSGSIZE;
	if (id == SCP415_READY || (id == SCP415_SENSOR && n == N_FRAME &&
	    m[1] == N_NOTIFY && !m[2])) {
		if ((id == SCP415_READY && t->state.ready) ||
		    (id == SCP415_SENSOR && t->state.init))
			return -ESTALE;
		ret = scp422_event(&t->state, SCP422_RX, slot, SCP422_SLOT);
		if (!ret)
			complete(id == SCP415_READY ? &t->ready : &t->init);
		return ret;
	}
	if (id == SCP415_SENSOR && n == N_FRAME && m[1] == N_NOTIFY) {
		if (smp_load_acquire(&t->configured) && (m[2] == 4 || m[2] == 1))
			return tiny_fifo(t, get_unaligned_le32(m + 8));
		return 0;
	}
	if (id != SCP415_SENSOR && id != SCP415_CHRE)
		return 0;
	if (cmpxchg(&t->waiting, id, 0) != id)
		return -EPROTO;
	memcpy(t->response, m, n);
	t->length = n;
	complete(&t->reply);
	return 0;
}

#ifndef IMU_VIRT
static irqreturn_t tiny_irq(int irq, void *data)
{
	struct tiny *t = data;
	u32 status = readl(t->cfg + 0x1c);
	u8 slot[SCP422_SLOT];
	int ret;

	if (!status)
		return IRQ_NONE;
	if (status != BIT(0)) {
		ret = -EIO;
		disable_irq_nosync(irq);
	} else {
		memcpy_fromio(slot, t->tcm + SCP422_RX, sizeof(slot));
		ret = tiny_rx(t, slot);
		if (ret || get_unaligned_le32(slot) == SCP415_READY)
			pr_info_ratelimited("tiny449: ipi=%u bytes=%u rc=%d\n",
					    get_unaligned_le32(slot),
					    get_unaligned_le32(slot + 4), ret);
		writel(BIT(2), t->cfg + 0x28);
		writel(1, t->cfg + 0x20);
		writel(1, t->cfg + 0x1c);
	}
	if (ret && !READ_ONCE(t->error)) {
		WRITE_ONCE(t->error, ret);
		scoped_guard(spinlock_irqsave, &t->imu.lock)
			t->imu.fault = true;
		complete_all(&t->ready);
		complete_all(&t->init);
		complete_all(&t->reply);
		pr_err("tiny449: IRQ error=%d\n", ret);
	}
	return IRQ_HANDLED;
}

#endif
static int tiny_wait(struct tiny *t, struct completion *event, unsigned int ms)
{
	if (!wait_for_completion_timeout(event, msecs_to_jiffies(ms)))
		return -ETIMEDOUT;
	return READ_ONCE(t->error);
}

/* В TCM MT6781 байтовые записи хвоста теряются. Как в memcpy_to_scp
 * Xiaomi, пишем только слова, сохраняя фактическую длину пакета. */
static int tiny_tx_slot(void __iomem *tx, u32 id, const void *data, u32 size)
{
	u8 padded[SCP422_SLOT - SCP422_HEADER] = {};
	void __iomem *payload = tx + SCP422_HEADER;
	unsigned int i;

	if (!size || size > sizeof(padded))
		return -EMSGSIZE;
	memcpy(padded, data, size);
	for (i = 0; i < size; i += 4)
		writel_relaxed(get_unaligned_le32(padded + i), payload + i);
	writel(size, tx + 4);
	writel(id, tx);
	if (readl(tx) != id || readl(tx + 4) != size)
		return -EIO;
	for (i = 0; i < size; i += 4)
		if (readl_relaxed(payload + i) != get_unaligned_le32(padded + i))
			return -EIO;
	return 0;
}

/* В get_reply Xiaomi ACK необязателен. Только первый ACK требует
 * ещё один кадр, а прямой ответ WRITE завершает обмен. */
static int tiny_write_reply(const u8 *p, u32 len, u32 seq, bool first)
{
	bool ack = first && len >= 14 && !get_unaligned_le32(p + 5);
	int ret = nano415_reply(p, len, seq, ack);

	return ret ?: (int)ack;
}

#ifndef IMU_VIRT
static int tiny_send(struct tiny *t, u32 id, const void *data, u32 size, u32 want)
{
	void __iomem *tx = t->tcm + SCP422_RX + SCP422_SLOT;
	u32 flag;
	int ret, end;

	if (READ_ONCE(t->error))
		return -EIO;
	ret = miel_scp_clk_split449(1);
	if (ret)
		return ret;
	ret = readl_poll_timeout(t->cfg + 0x28, flag, !(flag & 1), 10, 20000);
	if (!ret)
		ret = tiny_tx_slot(tx, id, data, size);
	if (!ret) {
		if (want) {
			reinit_completion(&t->reply);
			WRITE_ONCE(t->waiting, want);
		}
		writel(1, t->cfg + 0x28);
	}
	end = miel_scp_clk_split449(2);
	if (ret || end || !want)
		return ret ?: end;
	return tiny_wait(t, &t->reply, 500);
}
#else
static int tiny_send(struct tiny *t, u32 id, const void *data, u32 size, u32 want);
#endif

/* После регистрации IIO остальные запросы запуска уже завершены.
 * GET_DATA делит с ними один слот IPI. Ответ не содержит номера запроса,
 * поэтому после сбоя транспорта повтор запрещён даже при позднем ответе. */
static int tiny_read_light(struct imu_state *imu)
{
	struct tiny *t = container_of(imu, struct tiny, imu);
	struct nano_sample batch[IMU_COUNT] = {};
	const u8 *rsp = t->response;
	u8 msg[N_FRAME];
	int ret, direct = -ENODATA;

	scoped_guard(spinlock_irqsave, &imu->lock) {
		if (imu->fault || imu_fresh(imu, IMU_LIGHT) || t->light_busy ||
		    t->light_blocked)
			return -ENODATA;
		if (t->light_tried && time_before(jiffies, t->light_next))
			return t->light_direct;
		t->light_busy = true;
	}

	nano_request(msg, false);
	msg[0] = imu_sensors[IMU_LIGHT].handle;
	/* На bu27030nuc GET_DATA возвращает пустой data_unit_t. Xiaomi
	 * читает первый байт GET_RAW_DATA. У него нет времени SCP,
	 * поэтому кэшируем отдельно от FIFO до следующего запроса. */
	if (t->bu27030nuc) {
		msg[1] = N_CUST;
		put_unaligned_le32(N_LIGHT_RAW, msg + 4);
	}
	ret = tiny_send(t, SCP415_SENSOR, msg, sizeof(msg), SCP415_SENSOR);
	if (t->bu27030nuc) {
		if (!ret && t->length == N_FRAME && rsp[0] == msg[0] &&
		    rsp[1] == N_CUST && !rsp[2] &&
		    get_unaligned_le32(rsp + 4) == N_LIGHT_RAW)
			direct = rsp[8];
		else
			pr_warn_once("tiny449: bu27030nuc GET_RAW_DATA rc=%d len=%u id=%u action=%u err=%u\n",
				     ret, t->length, rsp[0], rsp[1], rsp[2]);
	} else if (!ret && t->length == N_FRAME && rsp[0] == msg[0] &&
		   rsp[1] == N_DATA && !rsp[2] && rsp[4] == msg[0] && !rsp[5]) {
		/* Новое событие FIFO может обогнать ответ. Не затираем его. */
		imu_accept(batch, rsp + 4);
		imu_publish(imu, batch);
	}

	guard(spinlock_irqsave)(&imu->lock);
	t->light_blocked = ret != 0;
	t->light_tried = true;
	t->light_next = jiffies + HZ;
	t->light_direct = direct;
	t->light_busy = false;
	return direct;
}

/* Отсутствие датчика допускает следующий запрос. Транспорт тоже может
 * вернуть -ENODEV, поэтому отказ датчика обозначаем отдельным результатом. */
enum { TINY_ABSENT = 1 };

static int tiny_enable(struct tiny *t, int idx)
{
	u8 pkt[34], msg[N_FRAME];
	char name[N_NAME];
	u32 seq = idx + 1;
	int ret, i;
	__le32 token;

	nano_request(msg, true);
	msg[0] = imu_sensors[idx].handle;
	ret = tiny_send(t, SCP415_SENSOR, msg, sizeof(msg), SCP415_SENSOR);
	if (ret)
		return ret;
	if (t->length != N_FRAME || t->response[0] != msg[0])
		return -EPROTO;
	t->response[0] = 0;
	ret = nano_name(t->response, t->length, name);
	if (idx >= IMU_MAG && (ret == -EREMOTEIO || ret == -EBADMSG))
		return TINY_ABSENT;
	if (ret)
		return ret;
	pr_info("tiny449: id=%u name=%s\n", msg[0], name);
	if (idx == IMU_LIGHT && !strcasecmp(name, "fakeAls"))
		return TINY_ABSENT;
	if (idx == IMU_LIGHT)
		t->bu27030nuc = !strcasecmp(name, "bu27030nuc");
	imu_command(pkt, seq, idx);
	ret = tiny_send(t, SCP415_CHRE, pkt, sizeof(pkt), SCP415_CHRE);
	for (i = 0; !ret && i < 2; i++) {
		int more = tiny_write_reply(t->response, t->length, seq, !i);

		/* При корректном WRITE с результатом 0 тоже возвращаем канал
		 * прошивке. После тайм-аута или битого кадра новый запрос опасен. */
		if (idx >= IMU_MAG && more == -EREMOTEIO && t->length == 15 &&
		    get_unaligned_le32(t->response + 5) == N_WRITE && !t->response[10]) {
			token = cpu_to_le32(t->length);
			ret = tiny_send(t, SCP415_TOKEN, &token, sizeof(token), 0);
			return ret ?: TINY_ABSENT;
		}
		if (more < 0) {
			pr_err("tiny449: CHRE seq=%u phase=%d bytes=%u rc=%d\n",
			       seq, i, t->length, more);
			return more;
		}
		token = cpu_to_le32(t->length);
		ret = tiny_send(t, SCP415_TOKEN, &token, sizeof(token),
				more ? SCP415_CHRE : 0);
		if (!more)
			break;
	}
	return ret;
}

static int tiny_sensors(struct tiny *t, unsigned int *enabled)
{
	int i, err;

	*enabled = 0;
	for (i = 0; i < IMU_COUNT; ++i) {
		stage = imu_sensors[i].name;
		err = tiny_enable(t, i);
		if (!err) {
			*enabled |= BIT(i);
			continue;
		}
		if (err == TINY_ABSENT) {
			pr_info("tiny449: %s absent\n", stage);
			continue;
		}
		if (i < IMU_MAG || READ_ONCE(t->error))
			return err;
		pr_warn("tiny449: optional %s unavailable: %d\n", stage, err);
		break;
	}
	return 0;
}

#ifndef IMU_VIRT
static int tiny_boot(struct tiny *t, struct device *dev)
{
	u8 hdr[16], config[N_FRAME];
	unsigned int enabled;
	int err, i;

	stage = "ready";
	err = tiny_wait(t, &t->ready, 30000);
	if (err)
		return err;
	stage = "init";
	err = tiny_wait(t, &t->init, 10000);
	if (err)
		return err;
	stage = "config";
	err = scp415_config(&t->state, hdr, config);
	if (err)
		return err;
	memcpy_toio(t->ring, hdr, sizeof(hdr));
	smp_store_release(&t->configured, true);
	err = tiny_send(t, SCP415_SENSOR, config, N_FRAME, SCP415_SENSOR);
	if (err)
		return err;
	err = nano_header(t->response, t->length, N_CFG);
	if (err)
		return err;
	err = tiny_sensors(t, &enabled);
	if (err)
		return err;
	stage = "samples";
	for (i = 0; i < 150; ++i) {
		if (READ_ONCE(t->error))
			return t->error;
		err = imu_register(dev, &t->imu, "fleur-nanohub", enabled);
		if (err != -ENODATA)
			return err;
		msleep(20);
	}
	return -ENODATA;
}

static int tiny_grid(struct device_node *np)
{
	int pin = of_get_named_gpio(np, "vsram_chk_gpio", 0), first;
	struct gpio_desc *desc;

	if (pin < 0)
		return pin;
	/* Вход уже запрошен владельцем MD1. Не запрашивать его повторно
	 * и не менять режим вывода. */
	desc = gpio_to_desc(pin);
	if (!desc || gpiod_get_direction(desc) != 1)
		return -EPERM;
	first = gpiod_get_raw_value_cansleep(desc);
	usleep_range(100, 200);
	if (first < 0 || first != gpiod_get_raw_value_cansleep(desc))
		return -EAGAIN;
	return first;
}

static int tiny_probe_checked(struct platform_device *pdev)
{
	static const u32 address[] = { 0x10500000, 0x105c0000, 0x105c4000, 0x105d4000 };
	static const u32 length[] = { 0xc0000, 0x3000, 0x1000, 0x6000 };
	struct device *dev = &pdev->dev;
	struct device_node *dvfs;
	struct resource *res;
	struct clk *clk;
	struct tiny *t;
	int err, irq, grid, i;
	u32 info[8], size;
	void __iomem *mapped;

	if (!miel_ufs_a() || of_property_read_u32(dev->of_node, "scp_sramSize", &size) ||
	    size != 0xc0000 || of_property_match_string(dev->of_node, "core_1", "enable"))
		return -ENODEV;
	t = devm_kzalloc(dev, sizeof(*t), GFP_KERNEL);
	if (!t)
		return -ENOMEM;
	stage = "reservations";
	err = tiny_memory(t);
	if (err)
		return err;
	stage = "resources";
	for (i = 0; i < ARRAY_SIZE(address); i++) {
		res = platform_get_resource(pdev, IORESOURCE_MEM, i);
		if (!res || res->start != address[i] || resource_size(res) != length[i])
			return -ERANGE;
		mapped = devm_ioremap_resource(dev, res);
		if (IS_ERR(mapped))
			return PTR_ERR(mapped);
		if (!i)
			t->tcm = mapped;
		if (i == 1)
			t->cfg = mapped;
	}
	t->map.exclusive = true;
	irq = platform_get_irq(pdev, 0);
	if (irq <= 0)
		return irq ?: -EINVAL;
	stage = "emi-check";
	if (arm_smccc_1_1_get_conduit() != SMCCC_CONDUIT_SMC)
		return -ENODEV;
	err = tiny_protect(t, false);
	if (err)
		return err;
	stage = "grid";
	dvfs = of_find_node_by_path("/scp_dvfs");
	if (!dvfs)
		return -ENODEV;
	grid = of_device_is_available(dvfs) ? tiny_grid(dvfs) : -ENODEV;
	clk = of_clk_get(dvfs, 1);
	of_node_put(dvfs);
	if (IS_ERR(clk))
		return PTR_ERR(clk);
	err = grid < 0 ? grid : 0;
	if (err)
		goto put;
	stage = "clk26m";
	err = miel_scp_clk_split449(0);
	if (!err && clk_get_rate(clk) != 26000000)
		err = -ERANGE;
	if (err)
		goto put;
	pr_info("tiny449: checked 26MHz grid=%d start=%d\n", grid, start);
	if (!start) {
		stage = "checked";
		err = -ECANCELED;
		goto put;
	}
	err = clk_prepare_enable(clk);
	if (err)
		goto put;
	err = tiny_smc(0xc2000232, 1, 0, 0);
	if (err)
		goto disable;
	t->map.clocks = true;
	stage = "reset-state";
	if (readl(t->cfg) != 0 || readl(t->cfg + 0x1c) || (readl(t->cfg + 0x28) & 1)) {
		err = -EBUSY;
		goto release;
	}
	stage = "lk-tcm";
	for (i = 0; i < ARRAY_SIZE(info); ++i)
		info[i] = readl(t->tcm + 0x400 + i * 4);
	pr_info("tiny449: LK sizes=%x/%x/%x header=%x\n",
		info[1], info[3], info[5], info[7]);
	err = imu_handoff(info);
	if (err)
		goto release;
	t->ring = devm_ioremap_wc(dev, t->map.sens, SZ_1M);
	if (!t->ring) {
		err = -ENOMEM;
		goto release;
	}
	init_completion(&t->ready);
	init_completion(&t->init);
	init_completion(&t->reply);
	spin_lock_init(&t->imu.lock);
	stage = "irq";
	err = devm_request_threaded_irq(dev, irq, NULL, tiny_irq,
				       IRQF_ONESHOT | IRQF_NO_AUTOEN, "fleur-scp", t);
	if (err)
		goto release;
	stage = "sshub";
	err = miel_scp_power449(true, grid);
	if (err)
		goto release;
	t->map.dvfs = true;
	stage = "emi7";
	err = tiny_protect(t, true);
	if (err)
		goto power;
	t->map.emi7 = true;
	err = scp415_begin(&t->state, &t->map);
	if (err)
		goto power;
	stage = "handoff";
	/* LK оставляет карту неизменной до снятия сброса. */
	for (i = 0; i < ARRAY_SIZE(info); ++i)
		if (readl(t->tcm + 0x400 + i * 4) != info[i]) {
			err = -ESTALE;
			goto power;
		}
	if (miel_scp_clk_split449(0) || readl(t->cfg) || readl(t->cfg + 0x1c)) {
		err = -ESTALE;
		goto power;
	}
	memset_io(t->tcm + SCP422_RX + SCP422_SLOT, 0, SCP422_SLOT);
	enable_irq(irq);
	writel(1, t->cfg);
	err = tiny_boot(t, dev);
	/* После старта память и IRQ остаются у драйвера даже при отказе.
	 * Без подтверждения сна нельзя отключать питание живого SCP. */
	if (err)
		dev_err(dev, "tiny449: retained stage=%s err=%d\n", stage, err);
	else
		dev_info(dev, "tiny449: NanoHub accel+gyro ready\n");
	return 0;
power:
	if (miel_scp_power449(false, grid))
		dev_err(dev, "tiny449: SSHUB restore failed\n");
release:
	if (tiny_smc(0xc2000232, 0, 0, 0))
		dev_err(dev, "tiny449: 26M release failed\n");
disable:
	clk_disable_unprepare(clk);
put:
	clk_put(clk);
	return err;
}

/* platform_driver_probe возвращает общий ENODEV, сохраняем точную причину. */
static int tiny_probe(struct platform_device *pdev)
{
	int err = tiny_probe_checked(pdev);

	if (err)
		dev_info(&pdev->dev, "tiny449: probe stage=%s err=%d\n", stage, err);
	return err;
}

static const struct of_device_id tiny_match[] = {
	{ .compatible = "mediatek,scp" },
	{}
};

static struct platform_driver tiny_driver = {
	.driver = {
		.name = "fleur-tinysys",
		.of_match_table = tiny_match,
		.suppress_bind_attrs = true,
	},
};

static int __init tiny_load(void)
{
	int err;

	if (!miel_ufs_a())
		return -ENODEV;
	stage = "lk-status";
	err = tiny_lk_status();
	if (!err) {
		stage = "bind";
		err = platform_driver_probe(&tiny_driver, tiny_probe);
	}
	if (err) {
		pr_info("tiny449: no start stage=%s err=%d\n", stage, err);
		if (tiny_lk_restore())
			pr_err("tiny449: failed to restore LK status\n");
	}
	return err;
}
module_init(tiny_load);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur MT6781 TinySys v01 NanoHub");
#endif
