// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdint.h>
#include <poll.h>
#include <termios.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <zstd.h>

/* В сервисном initramfs уже есть libcrypto.so.3 для Partclone. */
extern unsigned char *SHA256(const unsigned char *, size_t, unsigned char *);

#define BLOCK (4U << 20)
#define DIGEST 32
#define ALIGNED __attribute__((aligned(4096)))
static unsigned char buf[BLOCK] ALIGNED, first[BLOCK] ALIGNED;
static unsigned char packed[BLOCK + 65536];
static unsigned char hashes[32768][DIGEST], zero[DIGEST];
static size_t count;
static uint64_t bytes;
static int fd;

static void reject(const char *what)
{
	printf("MIEL FAIL %s %d\n", what, errno);
	exit(1);
}

static void digest(const void *src, size_t len, unsigned char *result)
{
	if (!SHA256(src, len, result))
		reject("sha256");
}

static void read_at(uint64_t pos, size_t len)
{
	if (pos > bytes - len || pread(fd, buf, len, pos) != (ssize_t)len)
		reject("read");
}

static void save_at(const void *src, uint64_t pos, size_t len)
{
	if (pos > bytes - len || pwrite(fd, src, len, pos) != (ssize_t)len)
		reject("write");
}

static void check_chunk(size_t i, size_t n, const void *src)
{
	unsigned char h[DIGEST];

	digest(src, n, h);
	if (memcmp(hashes[i], h, DIGEST))
		reject("mismatch");
}

/* Один запрос — одна порция. Номер, смещение и полезные байты покрыты SHA-256.
 * На MUSB данные могут не дойти до ttyGS0 при длинной непрерывной передаче.
 * Повтор никогда не меняет адрес записи или номер блока. */
static unsigned int window = 16384, retries;
static unsigned char frame[16384];

static int read_frame(size_t wanted)
{
	struct pollfd p = { .fd = STDIN_FILENO, .events = POLLIN };
	size_t got = 0;

	while (got < wanted) {
		int ret = poll(&p, 1, got ? 180 : 6000);

		if (ret < 0 && errno == EINTR)
			continue;
		if (ret == 0)
			return 0;
		if (ret < 0 || !(p.revents & POLLIN))
			reject("poll");
		ssize_t n = read(STDIN_FILENO, frame + got, wanted - got);

		if (n <= 0)
			reject("usb");
		got += n;
	}
	return 1;
}

static uint32_t word(const unsigned char *data)
{
	uint32_t val;

	memcpy(&val, data, sizeof(val));
	return ntohl(val);
}

static void receive(void *dst, size_t i, size_t len)
{
	size_t offset = 0, size = 0;
	unsigned int faults = 0;
	unsigned char h[DIGEST];

	do {
		unsigned int want = window;

		if (offset)
			while (want > 512 && size - offset + 40 <= want / 2)
				want /= 2;
		printf("MIEL GET %zu %zu %u\n", i, offset, want);
		if (read_frame(want)) {
			digest(frame, want - DIGEST, h);
			if (!memcmp(frame + want - DIGEST, h, DIGEST) &&
			    word(frame) == i && word(frame + 4) == offset) {
				unsigned int header = offset ? 8 : 12;
				size_t take = want - header - DIGEST;

				if (!offset) {
					size = word(frame + 8);
					if (!size || size > sizeof(packed))
						reject("length");
				}
				if (take > size - offset)
					take = size - offset;
				memcpy(packed + offset, frame + header, take);
				offset += take;
				faults = 0;
				continue;
			}
		}
		retries++;
		if (++faults >= 12)
			reject("packet");
		if (window > 512)
			window /= 2;
		else if (window == 512)
			window = 480;
		usleep(15000);
		tcflush(STDIN_FILENO, TCIFLUSH);
	} while (!size || offset < size);
	if (ZSTD_decompress(dst, len, packed, size) != len)
		reject("zstd");
	check_chunk(i, len, dst);
}

static void probe(void)
{
	unsigned int tested = 0;

	for (size_t i = 0; i < count && tested < 12; i++) {
		size_t n = bytes - i * (uint64_t)BLOCK;

		if (n >= BLOCK && memcmp(hashes[i], zero, DIGEST)) {
			receive(buf, i, BLOCK);
			tested++;
		}
	}
	if (!tested)
		reject("empty");
	printf("MIEL PROBED %u %u %u\n", tested, window, retries);
}

static void load_image(void)
{
	unsigned char h[DIGEST];

	read_at(0, BLOCK);
	digest(buf, BLOCK, h);
	if (!memcmp(h, hashes[0], DIGEST))
		reject("already-loaded");
	if (!memcmp(hashes[0], zero, DIGEST))
		reject("empty-header");

	/* До первого изменения нужен правильный блок от подготовленной копии. */
	receive(first, 0, BLOCK);
	if (first[1080] != 0x53 || first[1081] != 0xef)
		reject("ext4");
	/* После загрузки изменятся метаданные, но UUID останется прежним. */
	if (buf[1080] == 0x53 && buf[1081] == 0xef &&
	    !memcmp(buf + 1128, first + 1128, 16))
		reject("already-installed");
	/* При повторном переносе сверяем и дозаписываем, сохраняя верные блоки. */
	puts("MIEL REPLACE");
	for (size_t i = 1; i < count; ++i) {
		uint64_t pos = i * (uint64_t)BLOCK;
		size_t len = bytes - pos < BLOCK ? bytes - pos : BLOCK;

		if (!(i % 64))
			printf("MIEL WRITE %zu %zu %u %u\n", i, count, window, retries);
		read_at(pos, len);
		digest(buf, len, h);
		if (!memcmp(h, hashes[i], DIGEST))
			continue;
		if (len == BLOCK && !memcmp(hashes[i], zero, DIGEST)) {
			memset(buf, 0, len);
		} else {
			receive(buf, i, len);
		}
		save_at(buf, pos, len);
	}
	if (fsync(fd))
		reject("flush");
	save_at(first, 0, BLOCK);
	if (fsync(fd))
		reject("commit");
	puts("MIEL FLUSHED");
}

static void verify(void)
{
	for (size_t i = 0; i < count; ++i) {
		uint64_t pos = i * (uint64_t)BLOCK;
		size_t len = bytes - pos < BLOCK ? bytes - pos : BLOCK;

		if (!(i % 128))
			printf("MIEL CHECK %zu %zu\n", i, count);
		read_at(pos, len);
		check_chunk(i, len, buf);
	}
	printf("MIEL VERIFIED %zu %llu\n", count, (unsigned long long)bytes);
}

static uint64_t milliseconds(void)
{
	struct timespec now;

	if (clock_gettime(CLOCK_MONOTONIC, &now))
		reject("clock");
	return (uint64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

static void stress(void)
{
	unsigned char ref[16 * 64 + 4096][DIGEST], h[DIGEST];
	unsigned int width = count >= 1024 ? 64 : 1;
	unsigned int scattered = count >= 1024 ? 4096 : 64;

	/* Два прохода с O_DIRECT. Окна по всей длине и переставленные чтения 4 КиБ. */
	for (unsigned int pass = 0; pass < 2; pass++) {
		uint64_t start = milliseconds(), total = 0;
		unsigned int items = 16 * width + scattered;

		for (unsigned int j = 0; j < items; j++) {
			unsigned int k = pass ? items - 1 - j : j;
			uint64_t off;
			size_t n;

			if (k < 16 * width) {
				off = ((bytes - width * (uint64_t)BLOCK) * (k / width) / 15)
					& ~(uint64_t)4095;
				off += (k % width) * (uint64_t)BLOCK;
				n = BLOCK;
			} else {
				off = ((uint64_t)k * 2654435761U % (bytes / 4096)) * 4096;
				n = 4096;
			}
			read_at(off, n);
			digest(buf, n, h);
			if (pass && memcmp(h, ref[k], DIGEST))
				reject("unstable");
			if (!pass)
				memcpy(ref[k], h, DIGEST);
			total += n;
			if ((j + 1) % 512 == 0)
				printf("MIEL READ %u %u\n", pass + 1, j + 1);
		}
		printf("MIEL PASS %u %u %llu %llu\n", pass + 1, items,
		       (unsigned long long)total, (unsigned long long)(milliseconds() - start));
	}
}

int main(int argc, char **argv)
{
	struct stat st;
	int ro = -1, sector = 0, load;
	char sectors[32];
	FILE *in;

	setvbuf(stdout, NULL, _IONBF, 0);
	if (argc != 4)
		reject("arguments");
	load = !strcmp(argv[1], "load");
	fd = open(argv[2], O_CLOEXEC | O_EXCL | O_DIRECT | O_NOFOLLOW |
		  (load ? O_RDWR : O_RDONLY));
	if (fd < 0 || fstat(fd, &st) || !S_ISBLK(st.st_mode) ||
	    ioctl(fd, BLKROGET, &ro) || ro != !load ||
	    ioctl(fd, BLKSSZGET, &sector) || sector != 4096 ||
	    ioctl(fd, BLKGETSIZE64, &bytes) || bytes < 16 * BLOCK ||
	    bytes > sizeof(hashes) / DIGEST * (uint64_t)BLOCK || bytes % 4096)
		reject("device");
	snprintf(sectors, sizeof(sectors), "%llu", (unsigned long long)(bytes / 512));
	if (strcmp(argv[3], sectors))
		reject("capacity");
	count = (bytes + BLOCK - 1) / BLOCK;
	in = fopen("/move.hashes", "rb");
	if (!in || fread(hashes, DIGEST, count, in) != count ||
	    fgetc(in) != EOF || ferror(in))
		reject("manifest");
	fclose(in);
	digest(buf, BLOCK, zero);
	if (load)
		load_image();
	else if (!strcmp(argv[1], "probe"))
		probe();
	else if (!strcmp(argv[1], "verify"))
		verify();
	else if (!strcmp(argv[1], "test"))
		stress();
	else
		reject("mode");
	if (close(fd))
		reject("close");
	return 0;
}
