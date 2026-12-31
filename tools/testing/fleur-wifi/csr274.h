/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/platform_device.h>
#include <linux/sizes.h>

/* Два представления одного reg совпадут даже при ошибке в DT.
 * Сверяем единственный диапазон с профилем v65 независимо от DT гостя.
 */
static bool miel_csr274(struct platform_device *pdev)
{
	struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, 0);

	return res && res->start == 0x18000000 && resource_size(res) == SZ_1M &&
	       !platform_get_resource(pdev, IORESOURCE_MEM, 1);
}
