// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include "../pwrap/miel-pwrap.h"
#include "../pwrap/board.h"
#include <linux/delay.h>
#include <linux/hwmon.h>
#include <linux/hwmon-sysfs.h>
#include <linux/power_supply.h>
#include "adc-math.h"
#include "adc-turn.h"

static struct device *parent;
static struct miel_calibration cal;

static int sample(unsigned int ch, int *result)
{
	u16 val;
	int ret = sample_turn(ch, &val);

	if (ret)
		return ret;
	switch (ch) {
	case 0:
		*result = battery_uv(val & 32767);
		return *result < 0 ? *result : 0;
	case 3:
		return ntc_deci(val & 4095, result);
	default:
		return chip_milli(val & 4095, cal.deg, cal.vts, cal.slope, result);
	}
}

// Для калибровки этого экземпляра Xiaomi задаёт шунт 5 мОм и 100 %.
static bool gauge_matches(void)
{
	struct device_node *np = of_find_node_by_path("/battery");
	u32 shunt, tune;
	bool ok = np && disabled("/battery") && disabled("/mt6358_gauge") &&
		  !of_property_read_u32(np, "R_FG_VALUE", &shunt) && shunt == 5 &&
		  !of_property_read_u32(np, "CAR_TUNE_VALUE", &tune) && tune == 100;

	of_node_put(np);
	return ok;
}

static int read_fg(int *result, bool car)
{
	u16 raw, hi;
	int ret = gauge_turn(car, &raw, &hi);

	if (!ret)
		*result = car ? car_uah(raw, hi) : gauge_ua(raw);
	return ret;
}

static int charger_status(void)
{
	struct power_supply *usb = power_supply_get_by_name("miel_usb");
	union power_supply_propval val;
	int ret;

	if (!usb)
		return POWER_SUPPLY_STATUS_UNKNOWN;
	ret = power_supply_get_property(usb, POWER_SUPPLY_PROP_STATUS, &val);
	power_supply_put(usb);
	return ret ? POWER_SUPPLY_STATUS_UNKNOWN : val.intval;
}

static bool profile_matches(void)
{
	struct device_node *chosen = of_find_node_by_path("/chosen");
	const char *args, *id;
	bool ok = false;

	if (chosen && !of_property_read_string(chosen, "bootargs", &args)) {
		id = strstr(args, "battery_id=");
		ok = id && (id == args || id[-1] == ' ') && id[11] == '0' &&
		     (!id[12] || id[12] == ' ') && !strstr(id + 1, "battery_id=");
	}
	of_node_put(chosen);
	return ok;
}

static int profile_left(int uv, int deci)
{
	static const int temps[] = {500, 250, 100, 0, -100};
	struct device_node *np;
	u32 data[ROWS * 3];
	char key[32];
	int last = 0, result = -ENODATA;

	if (!profile_matches() || deci < -100 || deci > 500 || uv < 2500000 || uv > 4550000)
		return -ENODATA;
	np = of_find_node_by_path("/battery");
	if (!np)
		return -ENODATA;
	for (int i = 0; i < ARRAY_SIZE(temps); i++) {
		int left;
		u32 temp;

		snprintf(key, sizeof(key), "TEMPERATURE_T%d", i);
		if (of_property_read_u32(np, key, &temp) || (int)temp != temps[i] / 10)
			break;
		snprintf(key, sizeof(key), "battery0_profile_t%d", i);
		if (of_property_count_u32_elems(np, key) != ARRAY_SIZE(data) ||
		    of_property_read_u32_array(np, key, data, ARRAY_SIZE(data)))
			break;
		left = remaining(data, uv);
		if (left < 0)
			break;
		if (i && deci >= temps[i]) {
			result = left + (last - left) * (deci - temps[i]) / (temps[i-1] - temps[i]);
			break;
		}
		last = left;
	}
	of_node_put(np);
	return result;
}

static DEFINE_MUTEX(soc_lock);
static int base_uah = -1, origin;
static bool provisional;

/*
 * При старте от батареи ток долго выше 200 мА.
 * Сразу считаем дельту CAR от первой оценки.
 * При малом токе уточняем её один раз.
 */
static int update_soc(int car, bool full)
{
	int uv, ua, tb, left, ret;
	const char *stage;

	ret = read_fg(&ua, false);
	if (ret) {
		pr_warn_ratelimited("miel-adc: current read failed rc=%d\n", ret);
		return -ENODATA;
	}
	if (base_uah >= 0 && abs(ua) > 200000)
		return 0;
	if (ua > 200000) {
		/* При зарядке напряжение завышено. */
		pr_info_ratelimited("miel-adc: waiting for lower charge current, uA=%d\n", ua);
		return -ENODATA;
	}
	if (sample(0, &uv) || sample(3, &tb)) {
		pr_warn_ratelimited("miel-adc: voltage or temperature unavailable\n");
		return -ENODATA;
	}
	if (base_uah < 0 || provisional) {
		left = profile_left(uv, tb);
		if (left < 0) {
			pr_warn_ratelimited("miel-adc: profile rc=%d uV=%d deciC=%d\n",
					    left, uv, tb);
			return left;
		}
		stage = provisional ? "refined" : "initial";
		provisional = ua < -200000;
		base_uah = left;
		origin = car;
		pr_info("miel-adc: SOC %s uV=%d uA=%d deciC=%d start=%d CAR=%d uAh\n",
			provisional ? "loaded" : stage, uv, ua, tb, left, car);
	}
	if (full && uv >= 4380000 && uv <= 4550000 && abs(ua) <= 100000) {
		base_uah = FULL_UAH;
		origin = car;
	}
	return 0;
}

static int capacity(int *value)
{
	int car, ret;
	bool full;

	guard(mutex)(&soc_lock);
	ret = read_fg(&car, true);
	if (ret) {
		pr_warn_ratelimited("miel-adc: CAR read failed rc=%d\n", ret);
		return ret;
	}
	full = charger_status() == POWER_SUPPLY_STATUS_FULL;
	if (base_uah < 0 || provisional || full) {
		ret = update_soc(car, full);
		if (ret)
			return ret;
	}
	ret = soc_percent(base_uah, car - origin, full);
	if (ret < 0) {
		pr_warn_ratelimited("miel-adc: CAR outside profile origin=%d now=%d\n",
				    origin, car);
		return ret;
	}
	*value = ret;
	return 0;
}

static int read_battery(struct power_supply *psy, enum power_supply_property prop,
			union power_supply_propval *val)
{
	switch (prop) {
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:
		return sample(0, &val->intval);
	case POWER_SUPPLY_PROP_CURRENT_NOW:
		return read_fg(&val->intval, false);
	case POWER_SUPPLY_PROP_CHARGE_COUNTER:
		return read_fg(&val->intval, true);
	case POWER_SUPPLY_PROP_CAPACITY:
		return capacity(&val->intval);
	case POWER_SUPPLY_PROP_STATUS:
		val->intval = charger_status();
		return 0;
	case POWER_SUPPLY_PROP_TEMP:
		return sample(3, &val->intval);
	default:
		return -EINVAL;
	}
}

static const enum power_supply_property props[] = {
	POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_PROP_CAPACITY, POWER_SUPPLY_PROP_CHARGE_COUNTER,
	POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_TEMP, POWER_SUPPLY_PROP_CURRENT_NOW,
};
static const struct power_supply_desc battery = {
	.name = "miel_battery",
	.type = POWER_SUPPLY_TYPE_BATTERY,
	.properties = props,
	.num_properties = ARRAY_SIZE(props),
	.get_property = read_battery,
};

static ssize_t temp1_input_show(struct device *dev, struct device_attribute *attr,
			       char *buf)
{
	int value, ret = sample(4, &value);

	if (ret)
		return ret;
	return sysfs_emit(buf, "%d\n", value);
}
static DEVICE_ATTR_RO(temp1_input);
// DA_VOSEL показывает код регулятора, а не напряжение на щупах.
static const struct {
	const char *label;
	unsigned int shift;
} rails[] = {
	{ "VPROC11", 0 }, { "VSRAM_PROC11", 8 },
	{ "VPROC12", 0 }, { "VSRAM_PROC12", 8 },
};

static int rail_uv(unsigned int i)
{
	u16 code;
	int ret = rail_turn(i, &code);

	if (ret)
		return ret;
	return selector_uv(code, rails[i].shift);
}

static ssize_t rail_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	int uv = rail_uv(to_sensor_dev_attr(attr)->index);

	if (uv < 0)
		return uv;
	return sysfs_emit(buf, "%d\n", DIV_ROUND_CLOSEST(uv, 1000));
}

static ssize_t label_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%s\n", rails[to_sensor_dev_attr(attr)->index].label);
}

static SENSOR_DEVICE_ATTR_RO(in0_input, rail, 0);
static SENSOR_DEVICE_ATTR_RO(in0_label, label, 0);
static SENSOR_DEVICE_ATTR_RO(in1_input, rail, 1);
static SENSOR_DEVICE_ATTR_RO(in1_label, label, 1);
static SENSOR_DEVICE_ATTR_RO(in2_input, rail, 2);
static SENSOR_DEVICE_ATTR_RO(in2_label, label, 2);
static SENSOR_DEVICE_ATTR_RO(in3_input, rail, 3);
static SENSOR_DEVICE_ATTR_RO(in3_label, label, 3);

static struct attribute *pmic_attrs[] = {
	&dev_attr_temp1_input.attr,
	&sensor_dev_attr_in0_input.dev_attr.attr, &sensor_dev_attr_in0_label.dev_attr.attr,
	&sensor_dev_attr_in1_input.dev_attr.attr, &sensor_dev_attr_in1_label.dev_attr.attr,
	&sensor_dev_attr_in2_input.dev_attr.attr, &sensor_dev_attr_in2_label.dev_attr.attr,
	&sensor_dev_attr_in3_input.dev_attr.attr, &sensor_dev_attr_in3_label.dev_attr.attr,
	NULL,
};
ATTRIBUTE_GROUPS(pmic);

static int monitor_init(void)
{
	struct power_supply *bat;
	struct device *hw;
	int ret, uv, tb, tc;

	if (!is_miel() || !gauge_matches())
		return -ENODEV;
	parent = root_device_register("miel_adc");
	if (IS_ERR(parent))
		return PTR_ERR(parent);
	ret = start_adc_worker();
	if (ret)
		goto fail;
	ret = devm_add_action_or_reset(parent, stop_adc_worker, NULL);
	if (ret)
		goto fail;
	ret = miel_pwrap_calibration(&cal);
	if (ret)
		goto fail;
	pr_info("miel-adc: MT6366 TDET=%u calibration=%u\n",
		!!(cal.tdet & BIT(1)), !!(cal.deg & BIT(8)));
	ret = sample(0, &uv);
	if (ret)
		goto fail;
	pr_info("miel-adc: battery uV=%d\n", uv);
	ret = sample(3, &tb);
	if (ret)
		goto fail;
	pr_info("miel-adc: battery deciC=%d\n", tb);
	ret = sample(4, &tc);
	if (ret)
		goto fail;
	pr_info("miel-adc: PMIC milliC=%d\n", tc);
	for (int i = 0; i < ARRAY_SIZE(rails); i++)
		pr_info("miel-adc: %s uV=%d\n", rails[i].label, rail_uv(i));
	bat = devm_power_supply_register(parent, &battery, NULL);
	if (IS_ERR(bat)) {
		ret = PTR_ERR(bat);
		goto fail;
	}
	hw = devm_hwmon_device_register_with_groups(parent, "miel_pmic", NULL, pmic_groups);
	if (!IS_ERR(hw))
		return 0;
	ret = PTR_ERR(hw);
fail:
	pr_warn("miel-adc: probe failed %d\n", ret);
	root_device_unregister(parent);
	return ret;
}

static void monitor_exit(void)
{
	root_device_unregister(parent);
}
module_init(monitor_init);
module_exit(monitor_exit);
MODULE_DESCRIPTION("MT6366 battery and PMIC monitor for Xiaomi miel");
MODULE_LICENSE("GPL");
