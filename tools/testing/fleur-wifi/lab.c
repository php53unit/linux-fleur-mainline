// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/of.h>
#include <linux/errno.h>
#include <linux/string.h>

/* Диагностический вывод извлечённых функций не засоряет протокол стенда. */
#undef pr_info
#undef pr_err
#undef pr_warn
#undef pr_notice
#define pr_info(...) do {} while (0)
#define pr_err(...) do {} while (0)
#define pr_warn(...) do {} while (0)
#define pr_notice(...) do {} while (0)
#include "model118.h"
#include "model119.h"
#include "model120.h"
#include "model121.h"
#include "model122.h"
#include "model123.h"
#include "model124.h"
#include "model125.h"
#include "model126.h"
#include "model127.h"
#include "model128.h"
#include "model129.h"
#include "model130.h"
#include "model131.h"
#include "model132.h"
#include "model133.h"
#include "model134.h"
#include "model135.h"
#include "model136.h"
#include "model137.h"
#include "model138.h"
#include "model139.h"
#include "model140.h"
#include "model141.h"
#include "model142.h"
#include "model143.h"
#include "model144.h"
#include "model145.h"
#include "model146.h"
#include "model147.h"
#include "model148.h"
#include "model149.h"
#include "model150.h"
#include "model151.h"
#include "model152.h"
#include "model153.h"
#include "model154.h"
#include "model155.h"
#include "model156.h"
#include "model157.h"
#include "model158.h"
#include "model159.h"
#include "model160.h"
#include "model161.h"
#include "model162.h"
#include "model163.h"
#include "model164.h"
#include "model165.h"
#include "model166.h"
#include "model167.h"
#include "model168.h"
#include "model169.h"
#include "model170.h"
#include "model171.h"
#include "model172.h"
#include "model173.h"
#include "model174.h"
#include "model175.h"
#include "model176.h"
#include "model177.h"
#include "model178.h"
#include "model179.h"
#include "model180.h"
#include "model181.h"
#include "model182.h"
#include "model183.h"
#include "model184.h"
#include "model187.h"
#include "model188.h"
#include "model189.h"
#include "model204.h"
#include "model205.h"
#include "model206.h"
#include "model207.h"
#include "model209.h"
#include "model210.h"
#include "model211.h"
#include "model212.h"
#include "model213.h"
#include "model216.h"
#include "model217.h"
#include "model218.h"
#include "model219.h"
#include "model220.h"
#include "model221.h"
#include "model222.h"
#include "model223.h"
#include "model224.h"
#include "model225.h"
#include "model226.h"
#include "model230.h"
#include "model231.h"
#include "model232.h"
#include "model233.h"
#include "model234.h"
#include "model235.h"
#include "model237.h"
#include "model240.h"
#include "model241.h"
#include "model242.h"
#include "model242_test.h"
#include "model244.h"
#include "model245.h"
#include "model246.h"
#include "model247.h"
#include "model248.h"
#include "model249.h"
#include "model250.h"
#include "model251.h"
#include "model252.h"
#include "model253.h"
#include "model254.h"
#include "model255.h"
#include "model256.h"
#include "model257.h"
#include "model258.h"
#include "model259.h"
#include "model260.h"
#include "model261.h"
#include "model262.h"
#include "model263.h"

static int __init lab_init(void)
{
	const char *args, *slot;
	const char *key = "androidboot.slot_suffix=";

	if (!of_machine_is_compatible("linux,dummy-virt") || !of_chosen ||
	    of_property_read_string(of_chosen, "bootargs", &args))
		return -ENODEV;
	slot = strstr(args, key);
	if (!slot || (slot != args && slot[-1] != ' ') ||
	    strstr(slot + 1, key) || strcmp(slot + strlen(key), "_b")) {
		printk(KERN_INFO "V79_SLOT_DENY\n");
		return -ENODEV;
	}
	if (run118() || run119() || run120() || run121() || run122() ||
	    run123() || run124() || run125() || run126() || run127() || run128() ||
	    run129() || run130() || run131() || run132() || run133() || run134() || run135() ||
	    run136() || run137() || run138() || run139() || run140() || run141() ||
	    run142() || run143() || run144() || run145() || run146() || run147() ||
	    run148() || run149() || run150() || run151() || run152() || run153() ||
	    run154() || run155() || run156() || run157() || run158() || run159() || run160() ||
	    run161() || run162() || run163() || run164() || run165() || run166() ||
	    run167() || run168() || run169() || run170() || run171() || run172() || run173() || run174() ||
	    run175() || run176() || run177() || run178() || run179() || run180() ||
	    run181() || run182() || run183() || run184() || run187() || run188() ||
	    run189(args) || run204() || run205() || run206() || run207() || run209() ||
	    run210() || run211() || run212() || run213() ||
	    run216() || run217() || run218() || run219() || run220() || run221() || run222() ||
	    run223() || run224() || run225() || run226() || run230() || run231() || run232() ||
	    run233() || run234() || run235() || run237() || run240() || run241() || run242() || run244() || run245() || run246() || run247() || run248() || run249() || run250() || run251() || run252() || run253() || run254() || run255() || run256() || run257() || run258() || run259() || run260() || run261() || run262() || run263())
		return -EIO;
	return 0;
}
static void __exit lab_exit(void) {}
module_init(lab_init);
module_exit(lab_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur MT6781 Wi-Fi models for QEMU virt");
