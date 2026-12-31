/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_IMU449_H
#define FLEUR_IMU449_H
#include <linux/iio/iio.h>
#include <linux/jiffies.h>
#include <linux/spinlock.h>
#include "nano415.h"

enum { IMU_ACCEL, IMU_GYRO, IMU_MAG, IMU_LIGHT, IMU_COUNT };
enum { FIFO_CAP = (SZ_1M - 16) / 44 * 44 };

/* В FIFO и GET_SENSOR_INFO передаётся handle, в ConfigCmd — handle + 1.
 * Порядок первых двух команд и их номера сохранены для Miel. */
static const struct {
	u8 handle, hz;
	int divisor;
	const char *name;
} imu_sensors[IMU_COUNT] = {
	[IMU_ACCEL] = { 0, 50, 1000, "accelerometer" },
	[IMU_GYRO]  = { 3, 50, 7505747, "gyroscope" },
	/* maghub: 100 отсчётов на мкТл, IIO измеряет поле в гауссах. */
	[IMU_MAG]   = { 1, 25, 10000, "magnetometer" },
	[IMU_LIGHT] = { 4, 5, 0, "light" },
};

struct imu_state {
	spinlock_t lock;
	struct nano_sample sample[IMU_COUNT];
	unsigned long arrival[IMU_COUNT];
	bool fault;
};

/* Сначала разбираем всю порцию. Ошибка второй оси или второго датчика
 * не должна менять данные, уже доступные приложениям. */
static int imu_accept(struct nano_sample samples[], const u8 *rec)
{
	struct nano_sample *s;
	u64 stamp;
	int idx, i;

	if (rec[1])
		return 0;
	for (idx = 0; idx < IMU_COUNT; ++idx)
		if (rec[0] == imu_sensors[idx].handle)
			break;
	if (idx == IMU_COUNT)
		return 0;
	s = &samples[idx];
	stamp = get_unaligned_le64(rec + 4);
	/* Повтор или ошибка дополнительного датчика не останавливает IMU
	 * и не продлевает срок действия последнего измерения. */
	if (!stamp || stamp <= s->timestamp)
		return idx >= IMU_MAG ? 0 : -ESTALE;
	if (idx == IMU_LIGHT) {
		s32 light = get_unaligned_le32(rec + 12);

		if (light < 0)
			return 0;
		s->axis[0] = light;
	} else {
		for (i = 0; i < 3; ++i)
			s->axis[i] = (s32)get_unaligned_le32(rec + 12 + i * 4);
	}
	s->timestamp = stamp;
	return 0;
}

static int imu_bounds(u32 rp, u32 wp, u32 bytes)
{
	return bytes != FIFO_CAP || rp > bytes || wp > bytes ||
		rp % 44 || wp % 44 ? -ERANGE : 0;
}

static void imu_publish(struct imu_state *imu, const struct nano_sample *batch)
{
	int i;

	guard(spinlock_irqsave)(&imu->lock);
	for (i = 0; i < IMU_COUNT; ++i) {
		if (batch[i].timestamp > imu->sample[i].timestamp) {
			imu->sample[i] = batch[i];
			imu->arrival[i] = jiffies;
		}
	}
}

static bool imu_fresh(const struct imu_state *imu, int i)
{
	unsigned int ms = i == IMU_LIGHT ? 2000 : 500;

	return !imu->fault && imu->sample[i].timestamp &&
		time_before(jiffies, imu->arrival[i] + msecs_to_jiffies(ms));
}

static int tiny_read_light(struct imu_state *imu);

static int imu_read(struct iio_dev *indio, const struct iio_chan_spec *ch,
		    int *val, int *val2, long mask)
{
	struct imu_state *imu = iio_device_get_drvdata(indio);
	unsigned int idx = ch->address;
	unsigned int axis = ch->modified ? ch->channel2 - IIO_MOD_X : 0;
	int direct = -ENODATA;

	if (idx >= IMU_COUNT || axis >= 3)
		return -EINVAL;
	if (mask == IIO_CHAN_INFO_SCALE && imu_sensors[idx].divisor) {
		*val = 1;
		*val2 = imu_sensors[idx].divisor;
		return IIO_VAL_FRACTIONAL;
	}
	if (mask != IIO_CHAN_INFO_RAW)
		return -EINVAL;
	if (idx == IMU_LIGHT)
		direct = tiny_read_light(imu);
	guard(spinlock_irqsave)(&imu->lock);
	if (imu_fresh(imu, idx))
		*val = imu->sample[idx].axis[axis];
	else if (!imu->fault && direct >= 0)
		*val = direct;
	else
		return -ENODATA;
	return IIO_VAL_INT;
}

#define IMU_AXIS(t, a, i) { .type = (t), .modified = 1, .channel2 = (a), \
	.address = (i), .info_mask_separate = BIT(IIO_CHAN_INFO_RAW), \
	.info_mask_shared_by_type = BIT(IIO_CHAN_INFO_SCALE) }
static const struct iio_chan_spec imu_axes[] = {
	IMU_AXIS(IIO_ACCEL, IIO_MOD_X, IMU_ACCEL),
	IMU_AXIS(IIO_ACCEL, IIO_MOD_Y, IMU_ACCEL),
	IMU_AXIS(IIO_ACCEL, IIO_MOD_Z, IMU_ACCEL),
	IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_X, IMU_GYRO),
	IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_Y, IMU_GYRO),
	IMU_AXIS(IIO_ANGL_VEL, IIO_MOD_Z, IMU_GYRO),
	IMU_AXIS(IIO_MAGN, IIO_MOD_X, IMU_MAG),
	IMU_AXIS(IIO_MAGN, IIO_MOD_Y, IMU_MAG),
	IMU_AXIS(IIO_MAGN, IIO_MOD_Z, IMU_MAG),
	{ .type = IIO_LIGHT, .address = IMU_LIGHT,
	  .info_mask_separate = BIT(IIO_CHAN_INFO_RAW) },
};
static const struct iio_info imu_info = { .read_raw = imu_read };

static int imu_register(struct device *dev, struct imu_state *imu, const char *name,
			unsigned int enabled)
{
	struct iio_dev *indio;
	struct iio_chan_spec *channels;
	int i, count = 0;

	scoped_guard(spinlock_irqsave, &imu->lock) {
		if (!imu_fresh(imu, IMU_ACCEL) || !imu_fresh(imu, IMU_GYRO))
			return -ENODATA;
	}
	indio = devm_iio_device_alloc(dev, sizeof(imu_axes));
	if (!indio)
		return -ENOMEM;
	channels = iio_priv(indio);
	for (i = 0; i < ARRAY_SIZE(imu_axes); ++i)
		if (enabled & BIT(imu_axes[i].address))
			channels[count++] = imu_axes[i];
	iio_device_set_drvdata(indio, imu);
	indio->name = name;
	indio->modes = INDIO_DIRECT_MODE;
	indio->channels = channels;
	indio->num_channels = count;
	indio->info = &imu_info;
	return devm_iio_device_register(dev, indio);
}

static void imu_command(u8 pkt[34], u32 seq, int idx)
{
	nano415_enable(pkt, seq, imu_sensors[idx].handle + 1, imu_sensors[idx].hz);
}

static int imu_layout(const struct scp415_map *m)
{
	if (!m->lk_nomap || !m->share_nomap)
		return -EACCES;
	if (m->lk != 0x9fc00000 || m->lk_size != 0x300000 ||
	    m->share < 0x50000000 || m->share > 0x90000000 - 0x320000 ||
	    m->share_size != 0x320000 || (m->share & 0xffffff) ||
	    m->sens != m->share)
		return -ERANGE;
	return 0;
}

/* В записи LK адреса абсолютные. Не используем её как указатель. */
static bool imu_lk_range(u32 start, u32 size)
{
	return start >= 0x9fc00000 && size && (u64)start + size <= 0x9ff00000;
}

static int imu_handoff(const u32 *info)
{
	/* LK MT6781 без CM4_A_dram оставляет struct_size из loader (0)
	 * и записывает -1 вместо длины. Принимаем только проверенную карту
	 * Fleur с двумя кэшами по 8 КиБ. Адрес DRAM не разыменовываем. */
	static const u32 fleur_v01[] = {
		0x9fc00000, 0x438, 0x9fc00800, 0xc0000 - 0x800 - 2 * SZ_8K,
		0x9fd00000, U32_MAX, 0, 0,
	};

	if (!imu_lk_range(info[0], info[1]) || !imu_lk_range(info[2], info[3]))
		return -EPROTO;
	if (!info[7])
		return memcmp(info, fleur_v01, sizeof(fleur_v01)) ? -EPROTO : 0;
	if (info[7] < 32 || info[7] > 0x5c0 - 0x400 || info[7] % 4)
		return -EPROTO;
	if (info[5] && (!imu_lk_range(info[4], info[5]) ||
	    (info[6] && !imu_lk_range(info[6], info[5]))))
		return -ERANGE;
	return 0;
}
#endif
