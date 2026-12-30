// SPDX-License-Identifier: GPL-2.0-only
/* FocalTech FT3518 application-mode input for the five-contact Zippo layout. */
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input/mt.h>
#include <linux/input/touchscreen.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/regmap.h>
#include <linux/regulator/consumer.h>
#include <linux/slab.h>

#define FT3518_POINTS 5
#define FT3518_HEADER 3
#define FT3518_STRIDE 6
#define FT3518_SIZE (FT3518_HEADER + FT3518_POINTS * FT3518_STRIDE)

struct ft3518 {
	struct regmap *map;
	struct input_dev *input;
	struct touchscreen_properties prop;
};

struct ft3518_point {
	u16 x, y;
	u8 id;
	u8 pressure;
};

/* Validate the entire frame before changing any input slots. */
static int ft3518_decode(const u8 *buf, struct ft3518_point *points)
{
	unsigned int seen = 0;
	int count = buf[2] & 0xf;
	int i, active = 0;

	if (count > FT3518_POINTS)
		return -EINVAL;

	buf += FT3518_HEADER;
	for (i = 0; i < FT3518_POINTS; i++, buf += FT3518_STRIDE) {
		u8 id = buf[2] >> 4;
		u8 event = buf[0] >> 6;

		if (id >= 10)
			break;
		if (id >= FT3518_POINTS || (seen & BIT(id)) || event == 3)
			return -EINVAL;
		seen |= BIT(id);
		if (event == 1) /* Explicit release, also handled by DROP_UNUSED */
			continue;

		points[active].id = id;
		points[active].x = ((buf[0] & 0xf) << 8) | buf[1];
		points[active].y = ((buf[2] & 0xf) << 8) | buf[3];
		points[active].pressure = buf[4] ?: 0x3f;
		active++;
	}

	return active == count ? active : -EINVAL;
}

static irqreturn_t ft3518_irq(int irq, void *data)
{
	struct ft3518 *ts = data;
	struct ft3518_point points[FT3518_POINTS];
	u8 buf[FT3518_SIZE];
	int i, count;

	if (regmap_bulk_read(ts->map, 0, buf, sizeof(buf)))
		return IRQ_HANDLED;

	count = ft3518_decode(buf, points);
	if (count < 0)
		return IRQ_HANDLED;

	for (i = 0; i < count; i++) {
		input_mt_slot(ts->input, points[i].id);
		input_mt_report_slot_state(ts->input, MT_TOOL_FINGER, true);
		touchscreen_report_pos(ts->input, &ts->prop, points[i].x,
				       points[i].y, true);
		input_report_abs(ts->input, ABS_MT_PRESSURE, points[i].pressure);
	}
	input_mt_sync_frame(ts->input);
	input_sync(ts->input);
	return IRQ_HANDLED;
}

static const struct regmap_config ft3518_map = {
	.reg_bits = 8,
	.val_bits = 8,
};

static void ft3518_disable_supply(void *data)
{
	regulator_disable(data);
}

static void ft3518_assert_reset(void *data)
{
	gpiod_set_value_cansleep(data, 1);
}

/*
 * For a DT client, require both real supply references and the reset GPIO.
 * Lenovo's FT3518 powers the analog rail before the I/O rail and pulses
 * reset low for 20 ms, then waits 200 ms. Do not enter the bootloader
 * or attempt firmware recovery if application mode does not respond.
 */
static int ft3518_power_on(struct device *dev)
{
	struct regulator *vdd, *iovcc;
	struct gpio_desc *reset;
	int ret;

	vdd = devm_regulator_get_optional(dev, "vdd");
	if (IS_ERR(vdd))
		return PTR_ERR(vdd);

	iovcc = devm_regulator_get_optional(dev, "iovcc");
	if (IS_ERR(iovcc))
		return PTR_ERR(iovcc);

	reset = devm_gpiod_get(dev, "reset", GPIOD_ASIS);
	if (IS_ERR(reset))
		return PTR_ERR(reset);

	ret = regulator_set_voltage(vdd, 2600000, 3300000);
	if (ret)
		return ret;

	ret = regulator_set_load(vdd, 15000);
	if (ret)
		return ret;

	ret = regulator_set_voltage(iovcc, 1800000, 1800000);
	if (ret)
		return ret;

	ret = regulator_enable(vdd);
	if (ret)
		return ret;

	ret = devm_add_action_or_reset(dev, ft3518_disable_supply, vdd);
	if (ret)
		return ret;

	ret = regulator_enable(iovcc);
	if (ret)
		return ret;

	ret = devm_add_action_or_reset(dev, ft3518_disable_supply, iovcc);
	if (ret)
		return ret;

	ret = gpiod_direction_output(reset, 1);
	if (ret)
		return ret;

	ret = devm_add_action_or_reset(dev, ft3518_assert_reset, reset);
	if (ret)
		return ret;

	msleep(20);
	gpiod_set_value_cansleep(reset, 0);
	msleep(200);

	return 0;
}

static int ft3518_wait_ready(struct regmap *map)
{
	unsigned int high, low;
	int attempt, ret;

	for (attempt = 0; attempt < 10; attempt++) {
		ret = regmap_read(map, 0xa3, &high);
		if (!ret)
			ret = regmap_read(map, 0x9f, &low);

		if (!ret && high == 0x54 && low == 0x52)
			return 0;

		if (attempt != 9)
			msleep(100);
	}

	return ret ?: -ENODEV;
}

/* Non-DT clients retain the pre-powered board contract. */
static int ft3518_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct ft3518 *ts;
	struct input_dev *input;
	int ret;

	if (client->irq <= 0 || !i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
		return -ENODEV;

	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	if (!ts)
		return -ENOMEM;

	ts->map = devm_regmap_init_i2c(client, &ft3518_map);
	if (IS_ERR(ts->map))
		return PTR_ERR(ts->map);

	if (dev->of_node) {
		ret = ft3518_power_on(dev);
		if (ret)
			return dev_err_probe(dev, ret, "failed to power touchscreen\n");
	}

	ret = ft3518_wait_ready(ts->map);
	if (ret)
		return dev_err_probe(dev, ret, "FT3518 application ID not ready\n");

	input = devm_input_allocate_device(dev);
	if (!input)
		return -ENOMEM;

	ts->input = input;
	input->name = "FocalTech FT3518";
	input->id.bustype = BUS_I2C;
	input_set_abs_params(input, ABS_MT_POSITION_X, 0, 4095, 0, 0);
	input_set_abs_params(input, ABS_MT_POSITION_Y, 0, 4095, 0, 0);
	input_set_abs_params(input, ABS_MT_PRESSURE, 0, 255, 0, 0);
	touchscreen_parse_properties(input, true, &ts->prop);
	ret = input_mt_init_slots(input, FT3518_POINTS,
				  INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	if (ret)
		return ret;

	ret = input_register_device(input);
	if (ret)
		return ret;

	return devm_request_threaded_irq(dev, client->irq, NULL, ft3518_irq,
					 IRQF_ONESHOT, dev_name(dev), ts);
}

static const struct i2c_device_id ft3518_ids[] = {
	{ "ft3518" },
	{ }
};
MODULE_DEVICE_TABLE(i2c, ft3518_ids);

static const struct of_device_id ft3518_of_match[] = {
	{ .compatible = "focaltech,ft3518" },
	{ }
};
MODULE_DEVICE_TABLE(of, ft3518_of_match);

static struct i2c_driver ft3518_driver = {
	.driver = {
		.name = "ft3518",
		.of_match_table = ft3518_of_match,
	},
	.probe = ft3518_probe,
	.id_table = ft3518_ids,
};
module_i2c_driver(ft3518_driver);

MODULE_DESCRIPTION("FocalTech FT3518 five-contact touchscreen");
MODULE_LICENSE("GPL");
