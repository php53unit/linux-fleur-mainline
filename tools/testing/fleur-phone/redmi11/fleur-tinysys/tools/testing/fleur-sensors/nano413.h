/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_NANO413_H
#define FLEUR_NANO413_H
#ifdef __KERNEL__
#include <linux/unaligned.h>
#include <linux/errno.h>
#include <linux/string.h>
#else
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <string.h>
#include <endian.h>
typedef uint8_t u8;
typedef int32_t s32;
typedef uint64_t u64;
static inline uint32_t get_unaligned_le32(const void *p)
{
	uint32_t n;
	memcpy(&n, p, sizeof(n));
	return le32toh(n);
}
static inline u64 get_unaligned_le64(const void *p)
{
	u64 n;
	memcpy(&n, p, sizeof(n));
	return le64toh(n);
}
#endif

enum { N_FRAME = 48, N_NAME = 16, N_DATA = 2, N_CUST = 5, N_LIGHT_RAW = 7, N_INFO = 12 };

struct nano_sample {
	u64 timestamp;
	s32 axis[3];
};

/* Запросы IPI используют ID_ACCELEROMETER = 0. Тип 1 относится к ConfigCmd. */
static inline void nano_request(u8 *tx, bool info)
{
	memset(tx, 0, N_FRAME);
	tx[1] = info ? N_CUST : N_DATA;
	if (info)
		tx[4] = N_INFO;
}

static inline int nano_header(const u8 *p, size_t size, u8 action)
{
	if (size != N_FRAME)
		return -EMSGSIZE;
	if (p[0] || p[1] != action)
		return -EPROTO;
	return p[2] ? -EREMOTEIO : 0;
}

static inline int nano_name(const u8 *p, size_t size, char *name)
{
	int err = nano_header(p, size, N_CUST);
	size_t n;

	if (err)
		return err;
	if (get_unaligned_le32(p + 4) != N_INFO)
		return -EPROTO;
	for (n = 0; n < N_NAME && p[8 + n]; ++n)
		if (p[8 + n] < 32 || p[8 + n] > 126)
			return -EBADMSG;
	if (!n || n == N_NAME)
		return -EBADMSG;
	memcpy(name, p + 8, n + 1);
	return 0;
}

static inline int nano_record(const u8 *p, struct nano_sample *sample)
{
	u64 timestamp;

	/* Вложенный handle и DATA_ACTION проверяем строго для модели.
	 * На реальном SCP эти два байта ещё предстоит проверить. */
	if (p[0] || p[1])
		return -EPROTO;
	timestamp = get_unaligned_le64(p + 4);
	if (!timestamp || timestamp <= sample->timestamp)
		return -ESTALE;
	for (int i = 0; i < 3; i++)
		sample->axis[i] = (s32)get_unaligned_le32(p + 12 + i * 4);
	sample->timestamp = timestamp;
	return 0;
}

static inline int nano_decode(const u8 *p, size_t size, struct nano_sample *sample)
{
	int err = nano_header(p, size, N_DATA);

	return err ? err : nano_record(p + 4, sample);
}

/* Только снимок в обычной памяти. Граница чтения приходит в уведомлении,
 * пока обрабатывается пакет, FIFO->wp может уже указывать на следующий. */
static inline int nano_fifo(const u8 *fifo, size_t bytes, size_t wp,
			    struct nano_sample *sample)
{
	struct nano_sample last = *sample;
	size_t rp, size;

	if (bytes < 16)
		return -EMSGSIZE;
	rp = get_unaligned_le32(fifo);
	size = get_unaligned_le32(fifo + 8);
	if (!size || size > bytes - 16 || size % 44 ||
	    rp > size || wp > size || rp % 44 || wp % 44)
		return -ERANGE;
	/* Штатный код допускает границу сразу после последней записи. */
	if (rp == size && wp != size)
		rp = 0;
	while (rp != wp) {
		const u8 *record = fifo + 16 + rp;

		if (!record[0] && !record[1]) {
			int err = nano_record(record, &last);

			if (err)
				return err;
		}
		rp += 44;
		if (rp == size && wp != size)
			rp = 0;
	}
	if (last.timestamp == sample->timestamp)
		return -ENODATA;
	*sample = last;
	return 0;
}
#endif
