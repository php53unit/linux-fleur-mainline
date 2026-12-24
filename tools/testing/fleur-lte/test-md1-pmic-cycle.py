#!/usr/bin/env python3
"""Проверить цикл питания MD1 на модели PWRAP."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/fleur-md1-pmic.c").read_text()
functions = source[source.index("int fleur_md1_pmic_prepare(void)"):
                   source.index("int fleur_md1_pmic_release(void)")]
board = (root / "drivers/net/wwan/fleur_ccci/fleur-md1-board.c").read_text()
callbacks = board[board.index("struct board_clock {"):board.index("static const struct clk_ops")]
callbacks += board[board.index("static void board_pmic_on("):board.index("static void board_flightmode(")]
prefix = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdio.h>
#define pr_err(...) ((void)0)
#define pr_info(...) ((void)0)
#define pr_warn(...) ((void)0)
#define dev_err(...) ((void)0)
#define mutex_lock(x) ((void)0)
#define mutex_unlock(x) ((void)0)
#define WRITE_ONCE(a,b) ((a)=(b))
#define READ_ONCE(a) (a)
#define container_of(a,b,c) ((b *)(a))
struct clk_hw { int value; };
struct domain { bool faulted; int state; };
static struct { struct device *owner; bool fault; int rail_error; struct domain domain; } board;
static int fleur_md1_domain_state(struct domain *d) { return d->state; }
static int fleur_md1_domain_on(struct domain *d)
{ assert(!d->state); d->state = 1; return 0; }
static int fleur_md1_domain_off(struct domain *d)
{ assert(d->state == 1); d->state = 0; return 0; }
struct miel_md1_rail411 { unsigned short vmodem_set, vmodem_actual, vsram_others, vsram_core; };
static struct {
    void *owner;
    bool core, prepared, pending, fault;
    struct miel_md1_rail411 snapshot, before_off;
    int before_off_error;
    int (*snapshot_fn)(struct miel_md1_rail411 *);
    int (*prepare_fn)(bool, unsigned char, unsigned char, unsigned char);
    int (*restore_fn)(void);
} rail;
static struct miel_md1_rail411 hardware;
static int restore_error, snapshot_error, writes, restores;
static int snapshot(struct miel_md1_rail411 *out)
{ if (snapshot_error) return snapshot_error; *out = hardware; return 0; }
static int prepare(bool core, unsigned char expected, unsigned char target, unsigned char sram)
{
    unsigned short *selected = core ? &hardware.vsram_core : &hardware.vsram_others;
    assert(expected == target);
    if (hardware.vmodem_set != expected || hardware.vmodem_actual != expected ||
        *selected != sram) return -EAGAIN;
    if (*selected != 0x4f) { *selected = 0x4f; writes++; }
    return 0;
}
static int restore(void)
{
    unsigned short *selected = rail.core ? &hardware.vsram_core : &hardware.vsram_others;
    unsigned short before = rail.core ? rail.snapshot.vsram_core : rail.snapshot.vsram_others;
    restores++;
    if (restore_error) return restore_error;
    if (*selected != 0x4f || hardware.vmodem_set != rail.snapshot.vmodem_set)
        return -EUCLEAN;
    if (*selected != before) { *selected = before; writes++; }
    return 0;
}
"""
tests = r"""
static void init(void)
{
    hardware = (struct miel_md1_rail411){0x3c, 0x3c, 0x40, 0x3a};
    rail.owner = &rail; rail.core = true; rail.prepared = rail.pending = rail.fault = false;
    rail.snapshot = hardware;
    rail.snapshot_fn = snapshot; rail.prepare_fn = prepare; rail.restore_fn = restore;
    restore_error = snapshot_error = writes = restores = 0;
}
static struct board_clock clock_md;
static void start(void)
{
    init();
    board.owner = clock_md.dev = (struct device *)&board;
    board.fault = clock_md.powered = false;
    board.domain.state = 0;
    hardware.vsram_core = rail.snapshot.vsram_core = 0x4f;
    board_pmic_on();
    assert(!board_clock_prepare(&clock_md.hw) && board_clock_is_enabled(&clock_md.hw));
    assert(writes == 0);
}
static void defer(void)
{
    start();
    hardware.vsram_core = 0x3a;
    hardware.vmodem_set = hardware.vmodem_actual = 0x18;
    board_clock_unprepare(&clock_md.hw);
    assert(!board_clock_is_enabled(&clock_md.hw) && !board.domain.state);
    assert(rail.prepared && rail.pending && !board.fault && !rail.fault);
    assert(fleur_md1_pmic_prepare() == -EAGAIN);
    board_pmic_on();
    assert(board_clock_prepare(&clock_md.hw) == -EAGAIN && !board.domain.state);
    assert(!writes && !restores && rail.snapshot.vmodem_set == 0x3c);
}
int main(void)
{
    init();
    assert(!fleur_md1_pmic_prepare() && hardware.vsram_core == 0x4f);
    assert(!fleur_md1_pmic_unprepare() && !rail.prepared && hardware.vsram_core == 0x3a);
    assert(!fleur_md1_pmic_prepare() && rail.prepared && hardware.vsram_core == 0x4f);
    init();
    assert(!fleur_md1_pmic_prepare());
    restore_error = -EUCLEAN;
    assert(fleur_md1_pmic_unprepare() == -EUCLEAN && rail.fault);
    int old = writes;
    assert(fleur_md1_pmic_prepare() < 0 && writes == old);
    init();
    assert(!fleur_md1_pmic_prepare());
    snapshot_error = -EIO;
    assert(fleur_md1_pmic_unprepare() == -EIO && rail.fault);
    init();
    assert(!fleur_md1_pmic_prepare());
    hardware.vmodem_set = hardware.vmodem_actual = 0x18;
    assert(fleur_md1_pmic_prepare() == -EUCLEAN && rail.fault);
    defer();
    hardware = rail.snapshot;
    board_pmic_on();
    assert(!board_clock_prepare(&clock_md.hw) && board_clock_is_enabled(&clock_md.hw));
    assert(!rail.pending && rail.prepared && restores == 1 && !writes);
    board_clock_unprepare(&clock_md.hw);
    assert(!rail.prepared && restores == 2 && !writes);
    defer();
    hardware = rail.snapshot;
    board.domain.state = 1;
    board_pmic_on();
    assert(board.fault && !restores && !writes && board_clock_prepare(&clock_md.hw) == -EPERM);
    defer();
    snapshot_error = -EAGAIN;
    board_pmic_on();
    assert(board.fault && rail.fault && !rail.pending && !restores && !writes);
    defer();
    hardware = rail.snapshot;
    restore_error = -EAGAIN;
    board_pmic_on();
    assert(board.fault && rail.fault && !rail.pending && restores == 1 && !writes);
    for (int n = 0; n < 6; n++) {
        start();
        if (n == 0) hardware.vsram_core = 0x3a;
        if (n == 1) hardware.vmodem_set = hardware.vmodem_actual = 0x18;
        if (n == 2) hardware.vmodem_actual = 0x18;
        if (n == 3) hardware.vsram_others++;
        if (n == 4) hardware.vmodem_actual = hardware.vmodem_set = 0;
        if (n == 5) restore_error = -EUCLEAN;
        board_clock_unprepare(&clock_md.hw);
        assert(board.fault && rail.fault && !writes && !rail.pending);
        board_pmic_on();
        assert(board_clock_prepare(&clock_md.hw) == -EPERM && !board.domain.state);
    }
    start();
    fleur_md1_pmic_before_off();
    board.domain.state = 0;
    hardware.vmodem_actual = hardware.vmodem_set = 0x18;
    hardware.vsram_core = 0x3a;
    assert(fleur_md1_pmic_unprepare() == -EUCLEAN && rail.fault && !rail.pending);
    assert(!writes && restores == 1);
    start();
    snapshot_error = -EIO;
    fleur_md1_pmic_before_off();
    snapshot_error = 0;
    board.domain.state = 0;
    assert(fleur_md1_pmic_unprepare() == -EIO && rail.fault && !restores);
    /* Если AP уже записывал VSRAM, понижение обеих линий остаётся конфликтом. */
    init();
    assert(!fleur_md1_pmic_prepare() && writes == 1);
    hardware.vmodem_actual = hardware.vmodem_set = 0x18;
    hardware.vsram_core = 0x3a;
    assert(fleur_md1_pmic_unprepare() == -EUCLEAN && rail.fault && !rail.pending);
    assert(writes == 1 && restores == 1);
    puts("Цикл питания MD1 проверен");
}
"""
model = prefix + functions + callbacks + tests
if sys.argv[1:] == ["--emit-c"]:
    sys.stdout.write(model)
    sys.exit(0)

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(model)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", str(path / "test.c"),
                    "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
