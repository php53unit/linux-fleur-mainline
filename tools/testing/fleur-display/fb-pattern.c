// SPDX-License-Identifier: GPL-2.0-only
/* Однократный тест изображения через fbdev для диагностики панели. */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/kd.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static uint32_t channel(unsigned int value, struct fb_bitfield field)
{
	if (!field.length || field.length > 16 || field.offset + field.length > 32)
		return 0;
	return ((value * ((1U << field.length) - 1) / 255) << field.offset);
}

int main(void)
{
	struct fb_var_screeninfo v;
	struct fb_fix_screeninfo f;
	static const unsigned char colors[][3] = {
		{255, 0, 0}, {0, 255, 0}, {0, 0, 255},
		{255, 255, 255}, {255, 255, 0}, {0, 255, 255},
	};
	int fd = open("/dev/fb0", O_RDWR);
	int tty = open("/dev/tty0", O_RDWR | O_NOCTTY);
	size_t bytes;
	unsigned char *mem;
	unsigned int x, y, pixel_bytes;

	if (fd < 0 || ioctl(fd, FBIOGET_FSCREENINFO, &f) ||
	    ioctl(fd, FBIOGET_VSCREENINFO, &v)) {
		perror("fbget");
		return 1;
	}
	printf("fb-pattern: %ux%u bpp=%u stride=%u\n",
	       v.xres, v.yres, v.bits_per_pixel, f.line_length);
	if (f.visual != FB_VISUAL_TRUECOLOR ||
	    (v.bits_per_pixel != 16 && v.bits_per_pixel != 32) ||
	    !v.xres || !v.yres)
		return 2;
	pixel_bytes = v.bits_per_pixel / 8;
	bytes = (size_t)f.line_length * v.yres_virtual;
	if (!bytes || bytes > f.smem_len ||
	    (uint64_t)(v.xoffset + v.xres) * pixel_bytes > f.line_length ||
	    (uint64_t)v.yoffset + v.yres > v.yres_virtual)
		return 3;
	mem = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (mem == MAP_FAILED) {
		perror("mmap");
		return 4;
	}
	/* Консоль не должна перерисовать полосы поверх теста. */
	if (tty >= 0)
		ioctl(tty, KDSETMODE, KD_GRAPHICS);
	for (y = 0; y < v.yres; y++) {
		unsigned char *row = mem + (size_t)(y + v.yoffset) * f.line_length;
		for (x = 0; x < v.xres; x++) {
			unsigned int i = (uint64_t)x * 6 / v.xres;
			uint32_t p = channel(colors[i][0], v.red) |
				channel(colors[i][1], v.green) |
				channel(colors[i][2], v.blue);
			unsigned char *dst = row + (size_t)(x + v.xoffset) * pixel_bytes;
			/* Нижняя четверть содержит шахматную сетку. */
			if (y >= v.yres * 3 / 4 && ((x / 40 + y / 40) & 1))
				p = 0;
			if (pixel_bytes == 4)
				*(uint32_t *)dst = p;
			else
				*(uint16_t *)dst = p;
		}
	}
	msync(mem, bytes, MS_SYNC);
	munmap(mem, bytes);
	close(fd);
	if (tty >= 0)
		close(tty);
	return 0;
}
