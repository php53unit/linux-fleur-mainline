// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU virt. Вход в PSCI заменён моделью, физические платы запрещены. */
#include <linux/amba/serial.h>
#include <linux/crc32.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/of_address.h>
#include <linux/reboot.h>
#include <linux/suspend.h>

#include "miel-rr.h"

#define TRACE_UART 0x09000000
#define TEST_WDT 0x7ff00000
#define TEST_RR 0x7ffe0000
#define TEST_TAG 0xb731
#define FRAME_MAGIC 0x31524d50 /* PMR1 */

static void __iomem *uart, *rr, *wdt;
static bool control;
module_param(control, bool, 0400);
static bool reject, consumed;
static int result;
enum { NO_RESET, RESET_CALL, RESET_RESUME };
static unsigned int reset;
module_param(reset, uint, 0400);
module_param(reject, bool, 0400);

/* При остановленном времени syscore нельзя ждать по jiffies. */
static int record(const char *step, int rc)
{
	__le32 frame[4];
	u32 value, flags;
	int id = match_string(miel_rr_steps, ARRAY_SIZE(miel_rr_steps), step);
	int i;

	if (id < 0 || !miel_rr_write(rr, TEST_TAG, true, id, rc) ||
	    !miel_rr_read(rr, &value))
		return -EIO;

	frame[0] = cpu_to_le32(FRAME_MAGIC);
	frame[1] = cpu_to_le32(value);
	frame[2] = cpu_to_le32(~value);
	frame[3] = cpu_to_le32(crc32_le(~0U, (u8 *)frame, 12) ^ ~0U);
	for (i = 0; i < sizeof(frame); i++) {
		if (readl_poll_timeout_atomic(uart + UART01x_FR, flags,
					      !(flags & UART01x_FR_TXFF), 1, 500))
			return -ETIMEDOUT;
		writel(((u8 *)frame)[i], uart + UART01x_DR);
	}
	return readl_poll_timeout_atomic(uart + UART01x_FR, flags,
					 !(flags & UART01x_FR_BUSY), 1, 1000);
}

/* Та же модель TOPRGU, что в test-wdt25.sh. Ключ записи в RAM не исчезает. */
static bool watchdog_matches(u32 mode)
{
	return (readl(wdt) & 0xffffff) == mode &&
	       (readl(wdt + 4) & 0xffe0) == 0xf000;
}

static int reset_without_rr(void)
{
	/* Имитируем очистку SRAM загрузчиком до чтения новым ядром. */
	memset_io(rr, 0, MIEL_RR_SIZE);
	if (!readl(rr + RR_SUSPEND) && !readl(rr + RR_CHECK))
		emergency_restart();
	return -EIO;
}

static int trace_enter(suspend_state_t state)
{
	if (state != PM_SUSPEND_MEM || consumed || num_online_cpus() != 1 ||
	    !irqs_disabled() || !watchdog_matches(control ? 0x5d : 0x5c))
		return -EINVAL;
	consumed = true;
	result = record("psci_call", 0);
	if (result)
		return result;
	if (reset == RESET_CALL)
		return reset_without_rr();
	if (reject && record("psci_reject", -1))
		return -EIO;
	result = reject ? -EOPNOTSUPP : 0;
	if (record("psci_return", result))
		return -EIO;
	return result;
}

static void trace_end(void)
{
	if (!consumed || num_online_cpus() != 8 || irqs_disabled() ||
	    !watchdog_matches(0x5d))
		return;
	/* Окно после включения WDT, до завершающей метки. */
	if (reset == RESET_RESUME) {
		reset_without_rr();
		return;
	}
	record("end", result);
}

static const struct platform_suspend_ops trace_ops = {
	.valid = suspend_valid_only_mem,
	.enter = trace_enter,
	.end = trace_end,
};

static int __init pm25_trace_init(void)
{
	struct device_node *np __free(device_node) =
		of_find_node_by_path("/pl011@9000000");
	const u32 header[16] = { 0x43474244, 64, 128, 16, 192, 256, 64,
				[10] = 2048, [11] = 320 };
	struct resource res;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel") ||
	    !of_property_read_bool(of_root, "fleur,pm25-uart-test") ||
	    !of_property_read_bool(of_root, "fleur,wdt25-test") ||
	    !np || !of_device_is_compatible(np, "arm,pl011") ||
	    of_device_is_available(np) || of_address_to_resource(np, 0, &res) ||
	    res.start != TRACE_UART || resource_size(&res) != SZ_4K ||
	    reset > RESET_RESUME || (reset && reject) || num_online_cpus() != 8)
		return -ENODEV;

	/* UART исключён из консоли, резерв в конце RAM не принадлежит Linux. */
	if (!request_mem_region(TRACE_UART, SZ_4K, "pm25-uart"))
		return -EBUSY;
	if (!request_mem_region(TEST_RR, MIEL_RR_SIZE, "pm25-rr"))
		goto release_uart;
	uart = ioremap(TRACE_UART, SZ_4K);
	rr = ioremap(TEST_RR, MIEL_RR_SIZE);
	wdt = ioremap(TEST_WDT, SZ_4K);
	if (!rr || !uart || !wdt || !watchdog_matches(0x5d)) {
		if (wdt)
			iounmap(wdt);
		if (uart)
			iounmap(uart);
		if (rr)
			iounmap(rr);
		release_mem_region(TEST_RR, MIEL_RR_SIZE);
		goto release_uart;
	}
	memset_io(rr, 0, MIEL_RR_SIZE);
	memcpy_toio(rr, header, sizeof(header));
	writel(UART01x_CR_UARTEN | UART011_CR_TXE, uart + UART011_CR);
	suspend_set_ops(&trace_ops);
	return 0;

release_uart:
	release_mem_region(TRACE_UART, SZ_4K);
	return -EBUSY;
}
module_init(pm25_trace_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel PM25 QEMU-only PSCI model with external trace");
