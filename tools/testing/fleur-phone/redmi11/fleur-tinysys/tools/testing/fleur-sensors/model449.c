// SPDX-License-Identifier: GPL-2.0-only
/* Только virt. Включает рабочие функции RX, разбора очереди и IIO,
 * без зависимостей от владельцев платы или обращений к регистрам. */
#include <linux/vmalloc.h>
#define IMU_VIRT
#include "fleur_tinysys.c"
#include "fixture.h"

static struct device *parent;
static unsigned int fault;
module_param(fault, uint, 0);
static struct tiny model;
static bool token_due;
static unsigned int light_requests;

static int model_raw(struct tiny *t, const u8 *p)
{
	struct nano_sample batch[IMU_COUNT] = {};
	u8 *r = t->response;

	light_requests++;
	if (memcmp(p, light_raw_request, N_FRAME))
		return -EINVAL;
	memcpy(r, light_raw_response, N_FRAME);
	t->length = N_FRAME;
	switch (fault) {
	case 37: if (light_requests == 2) r[8] = 0; break;
	case 38: t->length--; break;
	case 39: r[0] = 1; break;
	case 40: r[1] = N_DATA; break;
	case 41: r[2] = 1; break;
	case 42: r[5] = 1; break;
	case 43: return -ETIMEDOUT;
	case 44:
		batch[IMU_LIGHT].timestamp = 1;
		batch[IMU_LIGHT].axis[0] = 789;
		imu_publish(&t->imu, batch);
		break;
	case 45: if (light_requests > 1) r[2] = 1; break;
	}
	return 0;
}

static int model_light(struct tiny *t, const u8 *p)
{
	struct nano_sample batch[IMU_COUNT] = {};
	u8 *r = t->response;
	u64 stamp = get_unaligned_le64(light_record + 4);

	light_requests++;
	if (memcmp(p, light_request, N_FRAME))
		return -EINVAL;
	memcpy(r, light_response, N_FRAME);
	t->length = N_FRAME;
	switch (fault) {
	case 25: r[2] = 1; break;
	case 27: put_unaligned_le64(stamp + 1, r + 8); break;
	case 28: t->length--; break;
	case 29: r[0] = 0; break;
	case 30: r[1] = N_CUST; break;
	case 31: r[4] = 3; break;
	case 32: r[5] = 1; break;
	case 33: put_unaligned_le32(U32_MAX, r + 16); break;
	case 34: put_unaligned_le64(0, r + 8); break;
	case 35: {
		/* Срок истёк, но до возврата из tiny_send пришёл поздний IPI. */
		u8 slot[SCP422_SLOT] = {};

		t->waiting = SCP415_SENSOR;
		put_unaligned_le32(SCP415_SENSOR, slot);
		put_unaligned_le32(N_FRAME, slot + 4);
		memcpy(slot + SCP422_HEADER, light_response, N_FRAME);
		if (tiny_rx(t, slot) || !completion_done(&t->reply) || t->waiting)
			return -EPROTO;
		pr_info("TINY449_LATE_IPI_OK\n");
		return -ETIMEDOUT;
	}
	case 36:
		batch[IMU_LIGHT].timestamp = stamp + 2;
		batch[IMU_LIGHT].axis[0] = 789;
		imu_publish(&t->imu, batch);
		break;
	}
	return 0;
}

/* Ответы моделируются на границе IPI. Выбор датчиков, формат команды
 * и решение о продолжении запуска проверяет тот же код, что на Miel. */
static int tiny_send(struct tiny *t, u32 id, const void *data, u32 size, u32 want)
{
	static const u8 *const commands[] = {
		config_command, gyro_command, mag_command, light_command,
	};
	const u8 *p = data;
	u32 seq;
	u8 ok;

	if (id == SCP415_TOKEN) {
		if (!token_due || size != 4 || get_unaligned_le32(p) != 15 || want)
			return -EINVAL;
		token_due = false;
		return 0;
	}
	if (want != id || token_due)
		return -EPROTO;
	if (id == SCP415_SENSOR) {
		if (size == N_FRAME && p[0] == 4 && p[1] == N_CUST && p[4] == N_LIGHT_RAW)
			return model_raw(t, p);
		if (size == N_FRAME && p[0] == 4 && p[1] == N_DATA)
			return model_light(t, p);
		if (size != N_FRAME || memcmp(p + 1, info_request + 1, N_FRAME - 1))
			return -EINVAL;
		if (p[0] == 1 && fault == 26)
			return -ENODEV; /* Отказ miel_scp_clk_split449. */
		memcpy(t->response, info_response, N_FRAME);
		t->response[0] = p[0];
		t->length = N_FRAME;
		if (p[0] == 1 && fault == 21)
			t->response[2] = 1;
		if (p[0] == 4 && fault == 22)
			memcpy(t->response + 8, "fakeAls", 8);
		if (p[0] == 4 && fault >= 37)
			memcpy(t->response + 8, "bu27030nuc", sizeof("bu27030nuc"));
		return 0;
	}
	if (id != SCP415_CHRE || size != 34)
		return -EINVAL;
	seq = get_unaligned_le32(p + 1);
	if (!seq || seq > ARRAY_SIZE(commands) || memcmp(p + 10, commands[seq - 1], 20))
		return -EPROTO;
	ok = !(fault == 23 && seq == 3);
	nano415_packet(t->response, seq, N_WRITE, &ok, 1);
	t->length = 15;
	if ((fault == 15 && seq == 2) || (fault == 24 && seq == 3))
		t->response[14] ^= 1;
	else
		token_due = true;
	return 0;
}

static int model_ipi(u32 id, const u8 *data, u32 n)
{
	u8 slot[SCP422_SLOT] = {};

	put_unaligned_le32(id, slot);
	put_unaligned_le32(n, slot + 4);
	memcpy(slot + 16, data, n);
	return tiny_rx(&model, slot);
}

static int test_write_reply(void)
{
	/* Прямой ответ на команду 1 от ICM4N607 на Miel. */
	u8 rsp[] = { 49, 1, 0, 0, 0, 145, 16, 0, 0, 1, 1, 76, 21, 210, 110 };
	u8 ack[14], zero = 0;

	nano415_packet(ack, 1, 0, NULL, 0);
	if (tiny_write_reply(rsp, sizeof(rsp), 1, true) ||
	    tiny_write_reply(ack, sizeof(ack), 1, true) != 1 ||
	    tiny_write_reply(rsp, sizeof(rsp), 1, false) ||
	    tiny_write_reply(ack, sizeof(ack), 1, false) != -EREMOTEIO ||
	    tiny_write_reply(rsp, sizeof(rsp), 2, true) != -ESTALE ||
	    tiny_write_reply(rsp, 8, 1, true) != -EMSGSIZE)
		return -EINVAL;
	rsp[14] ^= 1;
	if (tiny_write_reply(rsp, sizeof(rsp), 1, true) != -EBADMSG)
		return -EINVAL;
	nano415_packet(rsp, 1, N_WRITE, &zero, 1);
	if (tiny_write_reply(rsp, sizeof(rsp), 1, true) != -EREMOTEIO)
		return -EINVAL;
	pr_info("TINY449_WRITE_OK direct=1 ack_reply=1 duplicate=refused\n");
	return 0;
}

static int test_tx_slot(void)
{
	u32 mem[SCP422_SLOT / 4 + 1];
	void __iomem *tx = (__force void __iomem *)mem;
	u8 *payload = (u8 *)mem + SCP422_HEADER;
	static const u32 crc[IMU_COUNT] = { 0xc147e3d8, 0x6cd474ae, 0xaa5389c2, 0xc1bb5986 };
	u8 pkt[34], nack[14];
	int i;

	memset(mem, 0xa5, sizeof(mem));
	if (tiny_tx_slot(tx, SCP415_SENSOR, pkt, 0) != -EMSGSIZE ||
	    tiny_tx_slot(tx, SCP415_SENSOR, pkt, 273) != -EMSGSIZE)
		return -EINVAL;
	for (i = 0; i < IMU_COUNT; ++i) {
		imu_command(pkt, i + 1, i);
		if (tiny_tx_slot(tx, SCP415_CHRE, pkt, sizeof(pkt)) ||
		    mem[0] != SCP415_CHRE || mem[1] != sizeof(pkt) ||
		    mem[3] != 0xa5a5a5a5 || mem[13] != 0xa5a5a5a5 ||
		    memcmp(pkt, payload, sizeof(pkt)) || payload[34] || payload[35] ||
		    get_unaligned_le32(payload + 30) != crc[i])
			return -EIO;
	}
	/* Отказ с нулевым номером из реального обмена не разрешает данные. */
	nano415_packet(nack, 0, 1, NULL, 0);
	if (nano415_reply(nack, sizeof(nack), 1, true) != -ESTALE)
		return -EINVAL;
	pr_info("TINY449_TX32_OK len=34 padded=36 nack=refused\n");
	return 0;
}

static int test_lk_v01(void)
{
	u32 info[] = { 0x9fc00000, 0x438, 0x9fc00800, 0xbb800,
		       0x9fd00000, 0xffffffff, 0, 0 };
	int i;

	if (imu_handoff(info))
		return -EINVAL;
	for (i = 0; i < ARRAY_SIZE(info); ++i) {
		info[i] ^= 4;
		if (!imu_handoff(info))
			return -EINVAL;
		info[i] ^= 4;
	}
	info[7] = 68;
	if (imu_handoff(info) != -ERANGE)
		return -EINVAL;
	pr_info("TINY449_LK_V01_OK changed=8 sentinel=refused\n");
	return 0;
}

static int test_samples(void)
{
	struct nano_sample samples[IMU_COUNT] = {};
	u8 rec[44];

	if (imu_accept(samples, mag_record) || imu_accept(samples, light_record))
		return -EINVAL;
	memcpy(rec, light_record, sizeof(rec));
	put_unaligned_le64(21, rec + 4);
	put_unaligned_le32(U32_MAX, rec + 12);
	if (imu_accept(samples, rec) || samples[IMU_LIGHT].timestamp != 20)
		return -EINVAL;
	put_unaligned_le32(0, rec + 12);
	if (imu_accept(samples, rec) || samples[IMU_LIGHT].timestamp != 21 ||
	    samples[IMU_LIGHT].axis[0])
		return -EINVAL;
	memcpy(rec, mag_record, sizeof(rec));
	put_unaligned_le32(0, rec + 12);
	if (imu_accept(samples, rec) || samples[IMU_MAG].axis[0] != -3125)
		return -EINVAL;
	rec[1] = 1;
	put_unaligned_le64(81, rec + 4);
	if (imu_accept(samples, rec) || samples[IMU_MAG].timestamp != 80)
		return -EINVAL;
	pr_info("TINY449_OPTIONAL_SAMPLES_OK\n");
	return 0;
}

static int test_sensors(void)
{
	struct tiny *t = &model;
	struct scp415_map map = {
		.lk = 0x9fc00000, .lk_size = 0x300000, .share = 0x8f000000,
		.share_size = 0x320000, .sens = 0x8f000000,
		.lk_nomap = true, .share_nomap = true,
		.exclusive = true, .clocks = true, .dvfs = true, .emi7 = true,
	};
	u32 info[] = { 0x9fc00000, 0x2000, 0x9fc02000, 0xc0000, 0, 0, 0, 68 };
	u8 fifo[16], cfg[48], size[4];
	unsigned int enabled;
	u8 msg[48];
	int ret;

	nano_request(cfg, true);
	if (memcmp(cfg, info_request, N_FRAME) ||
	    nano_header(info_response, N_FRAME, N_CUST))
		return -EPROTO;
	nano_request(cfg, false);
	if (memcmp(cfg, data_request, N_FRAME))
		return -EPROTO;
	init_completion(&t->ready);
	init_completion(&t->init);
	init_completion(&t->reply);
	spin_lock_init(&t->imu.lock);
	switch (fault) {
	case 1: map.lk_nomap = false; break;
	case 2: map.share = map.lk; break;
	case 3: map.share_nomap = false; break;
	case 4: map.share_size -= 0x100; break;
	case 5: map.sens += 0x38200; break;
	case 6: map.emi7 = false; break;
	case 7: map.dvfs = false; break;
	case 8: map.clocks = false; break;
	case 9: map.exclusive = false; break;
	case 10: info[3] = 0xffffffff; break;
	case 11: info[7] = 0; break;
	}
	ret = imu_layout(&map);
	if (ret)
		return ret;
	ret = imu_handoff(info);
	if (ret)
		return ret;
	ret = scp415_begin(&t->state, &map);
	if (ret)
		return ret;
	if (fault == 12)
		return tiny_wait(t, &t->ready, 20);
	put_unaligned_le32(fault == 13 ? 1 : 0xc0000, size);
	ret = model_ipi(12, size, 4);
	if (ret)
		return ret;
	if (fault == 14)
		return tiny_wait(t, &t->init, 20);
	ret = model_ipi(8, init_event, 48);
	if (ret || !completion_done(&t->ready) || !completion_done(&t->init))
		return ret ?: -EINVAL;
	ret = scp415_config(&t->state, fifo, cfg);
	if (ret || get_unaligned_le32(cfg + 4) != map.share ||
	    memcmp(cfg, config_request, 4) || memcmp(cfg + 8, config_request + 8, 40))
		return -EINVAL;
	t->ring = (__force void __iomem *)vzalloc(SZ_1M);
	if (!t->ring)
		return -ENOMEM;
	memcpy_toio(t->ring, fifo, 16);
	t->configured = true;
	ret = tiny_sensors(t, &enabled);
	if (ret || token_due)
		return ret ?: -EINVAL;
	writel(FIFO_CAP - 44, t->ring);
	memcpy_toio(t->ring + 16 + FIFO_CAP - 44, data_response + 4, 44);
	memcpy_toio(t->ring + 16, gyro_record, 44);
	if (fault != 25 && fault < 27) {
		memcpy_toio(t->ring + 16 + 44, mag_record, 44);
		memcpy_toio(t->ring + 16 + 88, light_record, 44);
	}
	memcpy(msg, push_event, 48);
	if (fault == 25 || fault >= 27)
		put_unaligned_le32(44, msg + 8);
	if (fault == 16 || fault == 17)
		put_unaligned_le32(fault == 16 ? 43 : 0, msg + 8);
	ret = model_ipi(8, msg, 48);
	if (ret)
		return ret;
	if (fault == 18) {
		writel(0, t->ring);
		return model_ipi(8, msg, 48);
	}
	if (fault == 19)
		t->imu.arrival[1] -= HZ;
	if (fault == 20)
		t->imu.fault = true;
	return imu_register(parent, &t->imu, "model-dual", enabled);
}

static void clean(void)
{
	root_device_unregister(parent);
	if (fault >= 21)
		pr_info("TINY449_GET_DATA fault=%u requests=%u\n", fault, light_requests);
	vfree((__force void *)model.ring);
}

static int __init run(void)
{
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") || fault > 45)
		return -ENODEV;
	if (!fault) {
		struct device_node *node __free(device_node) =
			of_find_node_by_path("/scp@10500000");
		struct platform_device *dev;

		if (test_lk_v01() || test_tx_slot() || test_write_reply() || test_samples())
			return -EINVAL;
		if (!node || of_device_is_available(node))
			return -EINVAL;
		ret = tiny_lk_status();
		if (ret)
			return ret;
		dev = of_find_device_by_node(node);
		ret = dev && of_device_is_available(node) ? 0 : -ENODEV;
		platform_device_put(dev);
		if (tiny_lk_restore() || ret || of_device_is_available(node) ||
		    of_node_check_flag(node, OF_POPULATED))
			return -EIO;
		pr_info("TINY449_LK_RESTORE_OK\n");
	}
	parent = root_device_register("nano449-model");
	if (IS_ERR(parent))
		return PTR_ERR(parent);
	ret = test_sensors();
	if (ret)
		clean();
	pr_info("TINY449 fault=%u err=%d\n", fault, ret);
	return ret;
}
module_init(run);
module_exit(clean);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur TinySys and NanoHub test for QEMU only");
