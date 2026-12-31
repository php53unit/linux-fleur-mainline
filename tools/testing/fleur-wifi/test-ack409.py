"""Контроль границ RX1 и обработки ответа WIFI_START на ПК."""
from pathlib import Path
import subprocess
import tempfile

lab = Path(__file__).resolve().parent
source = r"""
#include <errno.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define HIF_RX_COALESCING_BUFFER_SIZE 3840
#define INIT_EVENT_ID_CMD_RESULT 1
struct INIT_WIFI_EVENT {
    uint16_t length, type;
    u8 ucEID, ucSeqNum, reserved[2], aucBuffer[];
};
struct INIT_EVENT_CMD_RESULT { u8 ucStatus, cid, reserved[2]; };
static const char *where;
static int error;
static u32 data;
static void miel_probe409(const char *name, int code, u32 detail)
{
    where = name;
    error = code;
    data = detail;
}
#include "ack409.h"

/* Запускаем код опроса без оборудования. Один шаг модели равен одному
 * тику, а регистры нумеруются с единицы, чтобы отловить нулевой адрес. */
#define TX_RING_FWDL_IDX_3 3
#define HIF_IMG_DL_STATUS_PORT_IDX 1
#define msecs_to_jiffies(ms) (ms)
#define time_before(a, b) ((long)((a) - (b)) < 0)
struct RTMP_TX_RING { u32 hw_cidx_addr, hw_didx_addr, TxCpuIdx; };
struct RTMP_RX_RING { u32 hw_cidx_addr, hw_didx_addr; };
struct GLUE_INFO {
    struct {
        struct RTMP_TX_RING TxRing[4];
        struct RTMP_RX_RING RxRing[2];
    } rHifInfo;
};
struct chip { u32 u2TxInitCmdPort, u2TxFwDlPort, sw_sync0; };
struct ADAPTER { struct GLUE_INFO *prGlueInfo; struct chip *chip_info; };
static unsigned long jiffies;
static u32 regs[] = {0, 12, 11, 2, 3, 0}, fail_at, reads, advance, fgIsBusAccessFailed;
static int wlanIsChipNoAck(struct ADAPTER *ad) { return !ad; }
static int kalDevRegRead(struct GLUE_INFO *gl, u32 reg, u32 *v)
{
    ++reads;
    if (!gl || reg < 1 || reg > 5 || reg == fail_at)
        return 0;
    *v = regs[reg];
    return 1;
}
static void usleep_range(int a, int b)
{
    if (a == 100 && b == 200 && ++jiffies == advance)
        regs[2] = regs[1];
}
#include "poll409.inc"

static int poll_test(void)
{
    struct GLUE_INFO gl = { .rHifInfo = {
        .TxRing[3] = {1, 2, 12}, .RxRing[1] = {3, 4},
    }};
    struct chip chip = {3, 3, 5};
    struct ADAPTER ad = {&gl, &chip};

    if (miel_before_start409(&ad) != -ETIMEDOUT || jiffies != 250 ||
        data != 0x000c000b || strcmp(where, "txpending"))
        return 1;
    jiffies = ~0UL - 3;
    advance = 7;
    if (miel_before_start409(&ad) || jiffies != advance)
        return 2;
    miel_start_timeout409(&ad, 0x21f66);
    if (error != -ETIMEDOUT || strcmp(where, "startpoll") || data != 0x060308c0)
        return 3;
    for (fail_at = 1; fail_at <= 5; fail_at++) {
        reads = 0;
        miel_start_timeout409(&ad, 0x21f66);
        if (reads != fail_at || strcmp(where, "startwait") || data != 0x21f66)
            return 4;
    }
    reads = 0;
    fgIsBusAccessFailed = 1;
    miel_start_timeout409(&ad, 0);
    if (miel_before_start409(&ad) != -EIO || reads || strcmp(where, "startwait"))
        return 5;
    return 0;
}

int main(void)
{
    u8 packet[3841] = { [24] = 1 };
    unsigned int i, j;

    for (i = 0; i <= sizeof(packet); i++) {
        int rc = miel_ack409(packet, i, 0);
        if (i < 32 || i > 3840) {
            if (rc != -EMSGSIZE || data != i || strcmp(where, "startlen"))
                return 1;
        } else if (rc) {
            return 2;
        }
    }
    for (i = 0; i < 256; i++) {
        for (j = 0; j < 256; j++) {
            packet[25] = j;
            error = 0;
            if (miel_ack409(packet, 32, i) != (i == j ? 0 : -ESTALE))
                return 3;
            if (i == j ? error : (error != -ESTALE || strcmp(where, "startseq")
                    || data != ((i << 24) | (1U << 16) | (j << 8))))
                return 4;
        }
    }
    for (i = 1; i < 256; i++) {
        packet[28] = i;
        if (miel_ack409(packet, 36, 255) != -EREMOTEIO ||
            data != (0xff01ff00U | i) || strcmp(where, "startstatus"))
            return 5;
    }
    for (i = 0; i < 256; i++) {
        packet[24] = i;
        if (i != 1 && (miel_ack409(packet, 32, 255) != -EPROTO ||
                       strcmp(where, "starteid")))
            return 6;
    }
    u32 packed;
    for (i = 0; i < 512; ++i) {
        for (j = 0; j < 512; ++j) {
            if (miel_tx409(i, i, j) != (i == j ? 0 : -EAGAIN) ||
                miel_tx409(i ^ 1, i, j) != -EIO ||
                miel_indices409(i, j, i & 15, j & 15, j, &packed) ||
                packed >> 23 != i || ((packed >> 14) & 511) != j ||
                ((packed >> 10) & 15) != (i & 15) || ((packed >> 6) & 15) != (j & 15) ||
                (packed & 63) != (j & 63))
                return 7;
        }
    }
    if (miel_tx409(512, 512, 0) != -EIO || miel_tx409(0, 0, 512) != -EIO ||
        miel_indices409(512, 0, 0, 0, 0, &packed) != -ERANGE ||
        miel_indices409(0, 512, 0, 0, 0, &packed) != -ERANGE ||
        miel_indices409(0, 0, 16, 0, 0, &packed) != -ERANGE ||
        miel_indices409(0, 0, 0, 16, 0, &packed) != -ERANGE)
        return 8;
    if (poll_test())
        return 9;
    puts("V409_ACK_OK lengths=3842 seq=65536 errors=255 wrong_eid=255 tx=262144 poll=ok");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / "ack"
    (target.parent / "linux").mkdir()
    (target.parent / "linux/delay.h").touch()
    subprocess.run(["cc", "-I", tmp, "-I", str(lab), "-x", "c", "-Wall", "-Wextra", "-Werror",
                    "-std=gnu11", "-O2", "-o", str(target), "-"], text=True, input=source, check=True)
    subprocess.run([target], check=True)
