// SPDX-License-Identifier: GPL-2.0-only
/*
 * Lenovo Zippo Goodix fingerprint platform resources.
 *
 * The Lenovo Goodix TEE driver describes a platform device, not an
 * AP-controlled SPI sensor. Do not expose a fingerprint userspace ABI
 * or request an IRQ before the event transport is implemented.
 */
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/gpio/consumer.h>
#include <linux/irq.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>
#include <linux/regulator/consumer.h>
#include <linux/slab.h>

struct goodix_fp {
	struct device *dev;
	struct regulator *supply;
	struct gpio_desc *reset;
	int irq;
	bool powered;
};

static int goodix_fp_runtime_resume(struct device *dev)
{
	struct goodix_fp *fp = dev_get_drvdata(dev);
	int ret;

	if (fp->powered)
		return 0;

	/* Assert the active-low reset before applying the analog supply. */
	ret = gpiod_direction_output(fp->reset, 1);
	if (ret)
		return ret;

	ret = regulator_enable(fp->supply);
	if (ret)
		return ret;

	/* Lenovo waits 12 ms after power and uses 3 ms reset delays. */
	msleep(12);
	usleep_range(3000, 3500);
	gpiod_set_value_cansleep(fp->reset, 0);
	usleep_range(3000, 3500);

	fp->powered = true;
	return 0;
}

static int goodix_fp_runtime_suspend(struct device *dev)
{
	struct goodix_fp *fp = dev_get_drvdata(dev);
	int ret;

	if (!fp->powered)
		return 0;

	gpiod_set_value_cansleep(fp->reset, 1);
	ret = regulator_disable(fp->supply);
	if (ret) {
		/* Runtime PM remains active on failure; restore reset state. */
		gpiod_set_value_cansleep(fp->reset, 0);
		usleep_range(3000, 3500);
		return ret;
	}

	fp->powered = false;
	return 0;
}

static void goodix_fp_power_cleanup(void *data)
{
	struct goodix_fp *fp = data;
	int ret;

	if (!fp->powered)
		return;

	/* On unbind, keep reset asserted even if the disable vote fails. */
	gpiod_set_value_cansleep(fp->reset, 1);
	ret = regulator_disable(fp->supply);
	if (ret)
		dev_warn(fp->dev, "failed to disable fingerprint supply: %d\n", ret);
	else
		fp->powered = false;
}

static int goodix_fp_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct goodix_fp *fp;
	int ret;

	fp = devm_kzalloc(dev, sizeof(*fp), GFP_KERNEL);
	if (!fp)
		return -ENOMEM;

	fp->dev = dev;
	/* Do not silently substitute a dummy regulator. */
	fp->supply = devm_regulator_get_optional(dev, "fingerprint");
	if (IS_ERR(fp->supply))
		return dev_err_probe(dev, PTR_ERR(fp->supply),
				     "fingerprint supply unavailable\n");

	/* Leave the line unchanged until an explicit runtime resume. */
	fp->reset = devm_gpiod_get(dev, "reset", GPIOD_ASIS);
	if (IS_ERR(fp->reset))
		return dev_err_probe(dev, PTR_ERR(fp->reset),
				     "reset GPIO unavailable\n");
	if (!gpiod_is_active_low(fp->reset))
		return dev_err_probe(dev, -EINVAL, "expected active-low reset\n");

	fp->irq = platform_get_irq(pdev, 0);
	if (fp->irq < 0)
		return fp->irq;
	if (irq_get_trigger_type(fp->irq) != IRQ_TYPE_EDGE_RISING)
		return dev_err_probe(dev, -EINVAL, "expected rising-edge IRQ\n");

	platform_set_drvdata(pdev, fp);

	ret = devm_add_action_or_reset(dev, goodix_fp_power_cleanup, fp);
	if (ret)
		return ret;

	/* No power vote, reset pulse or IRQ request at probe time. */
	ret = pm_runtime_set_suspended(dev);
	if (ret)
		return ret;

	return devm_pm_runtime_enable(dev);
}

static const struct dev_pm_ops goodix_fp_pm_ops = {
	RUNTIME_PM_OPS(goodix_fp_runtime_suspend, goodix_fp_runtime_resume, NULL)
};

static const struct of_device_id goodix_fp_of_match[] = {
	{ .compatible = "lenovo,zippo-goodix-fp" },
	{ }
};
MODULE_DEVICE_TABLE(of, goodix_fp_of_match);

static struct platform_driver goodix_fp_driver = {
	.probe = goodix_fp_probe,
	.driver = {
		.name = "goodix-fp-platform",
		.of_match_table = goodix_fp_of_match,
		.pm = &goodix_fp_pm_ops,
	},
};
module_platform_driver(goodix_fp_driver);

MODULE_DESCRIPTION("Lenovo Zippo Goodix fingerprint resource preparation");
MODULE_LICENSE("GPL");
