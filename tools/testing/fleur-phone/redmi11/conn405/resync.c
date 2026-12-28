// SPDX-License-Identifier: GPL-2.0-only
/* Experimental extension for the exact ARM64 build pinned in build.py. */
typedef unsigned char u8;
typedef unsigned int u32;

/* Layout of this build's __param entries, checked against bt411_enable. */
extern char __this_module, param_ops_bool;
static _Bool armed = 1;
extern volatile unsigned long jiffies;
static const struct parameter {
    const char *name;
    void *module, *ops;
    unsigned short perm;
    signed char level;
    unsigned char flags;
    void *arg;
} gps_resync __attribute__((section("__param"), used, aligned(8))) = {
    "gps_resync", &__this_module, &param_ops_bool, 0600, -1, 0, &armed
};
_Static_assert(sizeof(struct parameter) == 40, "unexpected param layout");
static const char info[] __attribute__((section(".modinfo"), used, aligned(1))) =
    "parmtype=gps_resync:bool\0parm=gps_resync:Arm one GPS RX sequence repair";

/* Only the single STP worker accesses this snapshot. No kernel pointers kept. */
static struct {
    u32 len;
    unsigned long stamp;
    u8 seq, type, expected, bytes[4095];
} previous;

/*
 * Called at bt411_read+0x1c0 after header, size and payload CRC validation.
 * tail = bt411 + 8192. The unmodified caller interprets the return value:
 * seq == expected: normal delivery; seq == expected-1: replay last ACK
 * and return -EAGAIN; otherwise fail with -ESTALE.
 */
u32 gps_rx_window(volatile u8 *tail, u32 seq, u32 type, const u8 *data, u32 len)
{
    u32 expected = tail[87];
    u32 gap = (seq - expected) & 7;

    /* Never guess direction beyond half the ring. No TX/BT state changes. */
    if (gap == 0 || gap > 3 || (type != 2 && type != 6) ||
        !len || len > sizeof(previous.bytes) || tail[92] || tail[93] ||
        tail[94] || tail[88] != ((expected + 7) & 7) ||
        !__atomic_load_n(&armed, __ATOMIC_RELAXED)) {
        previous.len = 0;
        return expected;
    }

    if (!previous.len) {
        previous.len = len;
        previous.stamp = jiffies;
        previous.type = type;
        previous.seq = seq;
        previous.expected = expected;
        for (u32 i = 0; i < len; ++i)
            previous.bytes[i] = data[i];
        /* First sighting: replay old ACK, do not advance or deliver. */
        return (seq + 1) & 7;
    }

    u32 saved = previous.len;
    previous.len = 0;
    if (jiffies - previous.stamp > 250 || saved != len || previous.seq != seq || previous.type != type ||
        previous.expected != expected)
        return expected;
    for (u32 i = 0; i < len; ++i)
        if (previous.bytes[i] != data[i])
            return expected;
    if (tail[92] || tail[93] || tail[94] ||
        !__atomic_exchange_n(&armed, 0, __ATOMIC_RELAXED))
        return expected;

    /* Acknowledge but discard the boundary packet after a gap. */
    tail[88] = seq;
    tail[87] = (seq + 1) & 7;
    return tail[87];
}
