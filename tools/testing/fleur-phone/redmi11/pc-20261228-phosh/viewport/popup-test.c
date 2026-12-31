/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Окно с настоящим xdg_popup, который намеренно выступает за границу родителя.
 * Синяя область — родитель, зелёная — меню, оранжевая — его крайняя кнопка. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell-client-protocol.h"

static struct wl_display *display;
static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm;
static struct wl_surface *menu;
static int left;

static void ping(void *data, struct xdg_wm_base *base, uint32_t serial)
{
	xdg_wm_base_pong(base, serial);
}
static const struct xdg_wm_base_listener wm_listener = { .ping = ping };

static void down(void *data, struct wl_touch *t, uint32_t serial, uint32_t time,
		 struct wl_surface *s, int32_t id, wl_fixed_t x, wl_fixed_t y)
{
	int px = wl_fixed_to_int(x);
	printf("TOUCH %s %d %d\n", s == menu ? "menu" : "parent", px, wl_fixed_to_int(y));
	if (s == menu && (left ? px < 40 : px >= 200))
		puts("EDGE");
	fflush(stdout);
}
static void up(void *data, struct wl_touch *t, uint32_t serial, uint32_t time, int32_t id) {}
static void motion(void *data, struct wl_touch *t, uint32_t time, int32_t id,
		   wl_fixed_t x, wl_fixed_t y) {}
static void frame(void *data, struct wl_touch *t) {}
static const struct wl_touch_listener touch_listener = {
	.down = down, .up = up, .motion = motion, .frame = frame, .cancel = frame,
};

static void caps(void *data, struct wl_seat *seat, uint32_t caps)
{
	static struct wl_touch *touch;
	if (!touch && (caps & WL_SEAT_CAPABILITY_TOUCH)) {
		touch = wl_seat_get_touch(seat);
		wl_touch_add_listener(touch, &touch_listener, NULL);
	}
}
static const struct wl_seat_listener seat_listener = { .capabilities = caps };

static void global(void *data, struct wl_registry *reg, uint32_t name,
		   const char *interface, uint32_t version)
{
	if (!strcmp(interface, "wl_compositor"))
		compositor = wl_registry_bind(reg, name, &wl_compositor_interface, 1);
	if (!strcmp(interface, "wl_shm"))
		shm = wl_registry_bind(reg, name, &wl_shm_interface, 1);
	if (!strcmp(interface, "xdg_wm_base")) {
		wm = wl_registry_bind(reg, name, &xdg_wm_base_interface, 1);
		xdg_wm_base_add_listener(wm, &wm_listener, NULL);
	}
	if (!strcmp(interface, "wl_seat")) {
		struct wl_seat *seat = wl_registry_bind(reg, name, &wl_seat_interface, 1);
		wl_seat_add_listener(seat, &seat_listener, NULL);
	}
}
static const struct wl_registry_listener registry_listener = { .global = global };

static void configured(void *data, struct xdg_surface *xdg, uint32_t serial)
{
	xdg_surface_ack_configure(xdg, serial);
	*(int *)data = 1;
}
static const struct xdg_surface_listener surface_listener = { .configure = configured };

static void show(struct wl_surface *s, struct xdg_surface *xdg, int width, int height)
{
	static int ready;
	int fd = memfd_create("viewport", MFD_CLOEXEC);
	int size = width * height * 4;
	assert(fd >= 0 && ftruncate(fd, size) == 0);
	uint32_t *p = mmap(NULL, size, PROT_WRITE, MAP_SHARED, fd, 0);
	assert(p != MAP_FAILED);
	for (int i = 0; i < width * height; i++) {
		int edge = left ? i % width < 40 : i % width >= width - 40;
		p[i] = s != menu ? 0xff285890 : edge ? 0xffff8c30 : 0xff24855d;
	}
	struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
	struct wl_buffer *buffer = wl_shm_pool_create_buffer(pool, 0, width, height,
							     width * 4, WL_SHM_FORMAT_XRGB8888);
	wl_shm_pool_destroy(pool);
	munmap(p, size);
	close(fd);
	ready = 0;
	xdg_surface_add_listener(xdg, &surface_listener, &ready);
	wl_surface_commit(s);
	while (!ready && wl_display_dispatch(display) >= 0) {}
	assert(ready);
	wl_surface_attach(s, buffer, 0, 0);
	wl_surface_damage(s, 0, 0, width, height);
	wl_surface_commit(s);
	assert(wl_display_roundtrip(display) >= 0);
}

int main(int argc, char **argv)
{
	int width = argc > 1 ? atoi(argv[1]) : 360;
	left = argc > 2 && !strcmp(argv[2], "left");
	assert(width >= 320 && width <= 1024);
	display = wl_display_connect(NULL);
	assert(display);
	struct wl_registry *reg = wl_display_get_registry(display);
	wl_registry_add_listener(reg, &registry_listener, NULL);
	assert(wl_display_roundtrip(display) >= 0 && compositor && wm && shm);
	struct wl_surface *parent = wl_compositor_create_surface(compositor);
	struct xdg_surface *root = xdg_wm_base_get_xdg_surface(wm, parent);
	struct xdg_toplevel *top = xdg_surface_get_toplevel(root);
	xdg_toplevel_set_app_id(top, "viewport-test");
	show(parent, root, width, 800);
	struct xdg_positioner *pos = xdg_wm_base_create_positioner(wm);
	xdg_positioner_set_size(pos, 240, 160);
	xdg_positioner_set_anchor_rect(pos, left ? 79 : width - 80, 200, 1, 1);
	xdg_positioner_set_anchor(pos, left ? XDG_POSITIONER_ANCHOR_TOP_RIGHT :
				   XDG_POSITIONER_ANCHOR_TOP_LEFT);
	xdg_positioner_set_gravity(pos, left ? XDG_POSITIONER_GRAVITY_BOTTOM_LEFT :
				     XDG_POSITIONER_GRAVITY_BOTTOM_RIGHT);
	menu = wl_compositor_create_surface(compositor);
	struct xdg_surface *popup = xdg_wm_base_get_xdg_surface(wm, menu);
	struct xdg_popup *child = xdg_surface_get_popup(popup, root, pos);
	show(menu, popup, 240, 160);
	puts("READY");
	fflush(stdout);
	while (access("close-popup", F_OK) != 0) {
		if (wl_display_roundtrip(display) < 0)
			return 1;
		usleep(30000);
	}
	xdg_popup_destroy(child);
	xdg_surface_destroy(popup);
	wl_surface_destroy(menu);
	while (wl_display_dispatch(display) >= 0) {}
	return 0;
}

