// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int32_t INT32;
typedef uint32_t UINT32, *PUINT32;
typedef uint8_t UINT8;
#define MTK_WCN_BOOL_FALSE 0
#define osal_memcpy memcpy
#define WMT_ERR_FUNC(...) ((void)0)
#define WMT_DBG_FUNC(...) ((void)0)
#define WMT_INFO_FUNC(...) ((void)0)
#define mtk_wcn_stp_dbg_dump_package() ((void)0)
#define wmt_core_trigger_assert() ((void)0)

static uint8_t command[20], event[16];
static unsigned int received;
static int tx_fail, rx_fail;
static uint8_t echo[13];
static int looping, replay;

static int wmt_core_tx(UINT8 *data, UINT32 n, PUINT32 sent, int raw)
{
	if (looping) {
		const uint8_t prefix[] = { 1, 2, 9, 0, 7 };

		assert(!raw && n == sizeof(echo) && !memcmp(data, prefix, 5));
		if (!replay)
			memcpy(echo + 5, data + 5, 8);
		*sent = n;
		return 0;
	}
	assert(!raw && n == sizeof(command));
	memcpy(command, data, n);
	*sent = n;
	return tx_fail;
}

static int wmt_core_rx(UINT8 *data, UINT32 n, PUINT32 got)
{
	if (looping) {
		assert(n == sizeof(echo));
		memcpy(data, echo, n);
		*got = n;
		return 0;
	}
	assert(n == sizeof(event) && received <= n);
	memcpy(data, event, received);
	*got = received;
	return rx_fail;
}

#include "reg335.inc"

typedef uint16_t UINT16;
typedef uint8_t *PUINT8;
typedef void *PVOID;
typedef int MTK_WCN_BOOL;
typedef struct { uintptr_t au4OpData[2]; } loop_op, *P_WMT_OP;
enum { WMTDRV_TYPE_LPBK = 0, DRV_STS_FUNC_ON = 1, MTK_WCN_BOOL_TRUE = 1 };
static struct { int eDrvStatus[1]; } gMtkWmtCtx;
static UINT8 gLpbkBuf[1029];
#define osal_memset memset
#define osal_memcmp memcmp
#define osal_sizeof sizeof
#define osal_assert(x) ((void)0)
#define wmt_lib_trigger_assert(...) ((void)0)
#include "loop335.inc"

static void check_echo(void)
{
	uint64_t token = 1, sent;
	loop_op op = { { sizeof(token), (uintptr_t)&token } };

	looping = 1;
	echo[0] = 2;
	echo[1] = 2;
	echo[2] = 9;
	assert(opfunc_lpbk(&op) == -2);
	gMtkWmtCtx.eDrvStatus[0] = DRV_STS_FUNC_ON;
	assert(!opfunc_lpbk(&op) && token == 1);
	/* Штатный код заменяет данные вызывающей стороны ответом. Для
	 * проверки нужно сохранить исходную метку отдельно до вызова. */
	replay = 1;
	sent = token = 2;
	assert(!opfunc_lpbk(&op) && token != sent && token == 1);
	replay = 0;
	token = sent;
	assert(!opfunc_lpbk(&op) && token == sent);
}

static int query(uint32_t *id)
{
	*id = 0;
	return wmt_core_reg_rw_raw(0, GEN_HCR, id, GEN_HCR_MASK);
}

int main(void)
{
	static const uint8_t expected[] = {
		1, 8, 16, 0, 2, 1, 0, 1, 8, 0, 0, 0x80, 0, 0, 0, 0, 255, 255, 0, 0
	};
	uint8_t previous[16], first[20];
	uint32_t id, old;
	unsigned int i;

	/* Синтетический ответ по шаблону драйвера, без предположения
	 * о фактическом HW_CODE и поле длины на устройстве. */
	_Static_assert(sizeof(WMT_SET_REG_RD_EVT) == sizeof(event), "event size");
	_Static_assert(sizeof(expected) == sizeof(command), "command size");
	memcpy(event, WMT_SET_REG_RD_EVT, sizeof(event));
	memcpy(event + 8, expected + 8, 4);
	event[12] = 0x81;
	event[13] = 0x67;
	received = sizeof(event);
	assert(!query(&old) && old == 0x6781);
	assert(!memcmp(command, expected, sizeof(command)));
	memcpy(previous, event, sizeof(event));
	memcpy(first, command, sizeof(command));

	/* Даже после пустого приёма следующий вызов принимает задержанный
	 * пакет предыдущего сеанса. Новый MCU в этом сценарии молчит. */
	received = 0;
	assert(query(&id) == -3);
	memcpy(event, previous, sizeof(event));
	received = sizeof(event);
	assert(!query(&id) && id == old && !memcmp(first, command, sizeof(first)));

	/* Проверяем только локальный разбор после STP. Нижние уровни могут
	 * отбрасывать часть таких пакетов до передачи в wmt_core_rx. */
	for (i = 0; i < 12; i++) {
		event[i] ^= 1;
		if (i < 8)
			assert(!query(&id) && id == old);
		else
			assert(query(&id) == -4 && !id);
		event[i] ^= 1;
	}
	for (received = 0; received < sizeof(event); received++)
		assert(query(&id) == -3 && !id);
	tx_fail = 1;
	assert(query(&id) == -2);
	tx_fail = 0;
	rx_fail = 1;
	assert(query(&id) == -3);
	check_echo();
	puts("V19_VM_EVENT335 replay=accepted header=8 address=4 short=16 errors=2 lpbk=requires_on echo=compared");
	return 0;
}
