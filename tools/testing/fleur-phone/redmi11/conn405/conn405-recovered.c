// SPDX-License-Identifier: GPL-2.0-only
/*
 * Partial semantic reconstruction of conn405.ko b39da219... for review.
 * Names and structure inferred. The original object supplies the actual I/O,
 * locking, counters, HCI, WMT and power-management code during relinking.
 */
typedef unsigned char byte;
enum { AGAIN = -11, BAD_MESSAGE = -74, PROTOCOL = -71, STALE = -116 };
struct stp {
    byte next_rx, last_rx, tx_seq;  // bt411 + 8192 + 87..89
    byte pending, hci_open, failed; // bt411 + 8192 + 92..94
};
extern int rx(byte *dest, unsigned count, unsigned long deadline);
extern int tx_ack(const byte *data, unsigned count);
extern unsigned short crc16(unsigned short seed, const byte *data, unsigned len);
extern void finish_tx(void);

/* .text 7710..7ba0. Diagnostic side effects omitted. Input buffer is
 * at bt411 + 80 with space for a 12-bit length and a two-byte trailer. */
int bt411_read_recovered(struct stp *s, byte *payload, unsigned *size,
                         unsigned long now)
{
    byte h[4];
    unsigned long deadline = now + 50;
    int rc = rx(h, 4, deadline);
    if (rc) return rc;
    if (h[0]==127 && h[1]==127 && h[2]==127 && h[3]==127) return AGAIN;
    if ((h[0]&0xc0)!=0x80 || (byte)(h[0]+h[1]+h[2])!=h[3]) return PROTOCOL;
    unsigned n = *size = ((h[1]&15)<<8) | h[2];
    unsigned type = h[1]>>4, seq = (h[0]>>3)&7, ack = h[0]&7;
    int fresh = 0;
    if (n) {
        rc = rx(payload,n+2,deadline);
        if (rc) return rc;
        if (type==5) return 5;
        if (crc16(0,payload,n)!=(payload[n] | (payload[n+1]<<8)))
            return BAD_MESSAGE;
        /* 78d0 reads next_rx. The extension replaces just this load. */
        unsigned expected = s->next_rx;
        fresh = seq==expected;
        if (!fresh && seq!=((expected+7)&7)) return STALE;
    } else if (h[1]) return PROTOCOL;

    if (s->pending && ack==s->tx_seq) {
        s->pending=0;
        finish_tx();
    }
    if (!n) return AGAIN;
    if (fresh) {
        s->last_rx=s->next_rx;
        s->next_rx=(s->next_rx+1)&7;
    }
    byte a = 0x80 | s->last_rx;
    byte reply[4]={a,0,0,a};
    rc=tx_ack(reply,4);
    if (rc) return rc;
    return fresh ? (int)type : AGAIN;
}

/* Terminal path of bt411_worker, 9b8c..9c54. The gps412_fault call
 * records the error, completes a pending request and wakes both readers.
 * The new code acts BEFORE this path. It cannot restart a sleeping worker. */
extern void mark_transport_failed_and_wake_clients(int error);
extern int kthread_should_stop(void);
extern void msleep_interruptible(unsigned ms);
void bt411_terminal_recovered(int error)
{
    mark_transport_failed_and_wake_clients(error);
    while (!kthread_should_stop())
        msleep_interruptible(1000);
}
