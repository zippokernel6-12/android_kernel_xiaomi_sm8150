// SPDX-License-Identifier: GPL-2.0-only
/*
 * Lenovo Zippo Goodix fingerprint platform resources.
 *
 * The Lenovo Goodix TEE driver describes a platform device, not an
 * AP-controlled SPI sensor. Only the Linux-side control and IRQ
 * notification are provided; authentication remains in the vendor TEE.
 */
#include <linux/compat.h>
#include <linux/cred.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/gpio/consumer.h>
#include <linux/fs.h>
#include <linux/interrupt.h>
#include <linux/irq.h>
#include <linux/kref.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/netlink.h>
#include <linux/of.h>
#include <linux/pid.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>
#include <linux/regulator/consumer.h>
#include <linux/sched/signal.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <net/net_namespace.h>
#include <net/netlink.h>
#include <net/sock.h>
#include <uapi/linux/goodix_fp.h>

struct goodix_fp {
	struct device *dev;
	struct regulator *supply;
	struct gpio_desc *reset;
	int irq;
	bool powered;
	/* ctrl_lock serializes file operations, IRQ state and PM references. */
	struct mutex ctrl_lock;
	struct kref ref;
	struct miscdevice misc;
	bool dead;
	bool opened;
	bool irq_enabled;
	bool power_ref;
	/* nl_lock protects the session and the held recipient socket. */
	struct sock *nl_sock;
	struct sock *peer;
	u32 portid;
	struct pid *owner;
	kuid_t owner_uid;
};

/* Protocol 25 is a single private endpoint in init_net. */
static DEFINE_MUTEX(goodix_fp_nl_lock);
static struct goodix_fp *goodix_fp_nl_device;

static void goodix_fp_free(struct kref *ref)
{
	kfree(container_of(ref, struct goodix_fp, ref));
}

static void goodix_fp_put(void *data)
{
	struct goodix_fp *fp = data;

	kref_put(&fp->ref, goodix_fp_free);
}

static void goodix_fp_clear_peer(struct goodix_fp *fp)
{
	lockdep_assert_held(&goodix_fp_nl_lock);
	if (fp->peer)
		sock_put(fp->peer);
	fp->peer = NULL;
	fp->portid = 0;
}

static void goodix_fp_nl_receive(struct sk_buff *skb)
{
	struct goodix_fp *fp;
	struct sock *peer = NETLINK_CB(skb).sk;
	struct nlmsghdr *nlh;

	/* Registration payload carries no trusted data. Validate framing only. */
	if (skb->len < NLMSG_HDRLEN || !peer || !NETLINK_CB(skb).portid ||
	    NETLINK_CB(skb).dst_group || !net_eq(sock_net(peer), &init_net))
		return;

	nlh = nlmsg_hdr(skb);
	if (!nlmsg_ok(nlh, skb->len) ||
	    (nlh->nlmsg_len != skb->len &&
	     NLMSG_ALIGN(nlh->nlmsg_len) != skb->len))
		return;

	/* af_netlink calls input synchronously from the sending task. */
	mutex_lock(&goodix_fp_nl_lock);
	fp = goodix_fp_nl_device;
	if (fp && fp->owner == task_tgid(current) &&
	    uid_eq(fp->owner_uid, current_euid()) &&
	    !sock_flag(peer, SOCK_DEAD)) {
		goodix_fp_clear_peer(fp);
		sock_hold(peer);
		fp->peer = peer;
		fp->portid = NETLINK_CB(skb).portid;
	}
	mutex_unlock(&goodix_fp_nl_lock);
}

static void goodix_fp_nl_peer_release(struct sock *sk, unsigned long *groups)
{
	struct goodix_fp *fp;

	mutex_lock(&goodix_fp_nl_lock);
	fp = goodix_fp_nl_device;
	if (fp && fp->peer == sk)
		goodix_fp_clear_peer(fp);
	mutex_unlock(&goodix_fp_nl_lock);
}

static int goodix_fp_nl_start(struct goodix_fp *fp)
{
	struct netlink_kernel_cfg cfg = {
		.input = goodix_fp_nl_receive,
		.release = goodix_fp_nl_peer_release,
	};
	int ret = 0;

	mutex_lock(&goodix_fp_nl_lock);
	if (goodix_fp_nl_device) {
		ret = -EBUSY;
		goto out;
	}

	fp->nl_sock = netlink_kernel_create(&init_net, GOODIX_FP_NETLINK, &cfg);
	if (!fp->nl_sock) {
		ret = -EADDRINUSE;
		goto out;
	}
	goodix_fp_nl_device = fp;
out:
	mutex_unlock(&goodix_fp_nl_lock);
	return ret;
}

static void goodix_fp_nl_stop(void *data)
{
	struct goodix_fp *fp = data;
	struct sock *sk;

	mutex_lock(&goodix_fp_nl_lock);
	goodix_fp_clear_peer(fp);
	put_pid(fp->owner);
	fp->owner = NULL;
	sk = fp->nl_sock;
	fp->nl_sock = NULL;
	goodix_fp_nl_device = NULL;
	mutex_unlock(&goodix_fp_nl_lock);

	/* Drop the kernel endpoint outside the callback lock. */
	netlink_kernel_release(sk);
}

static irqreturn_t goodix_fp_irq_thread(int irq, void *data)
{
	struct goodix_fp *fp = data;
	struct sk_buff *skb;
	struct nlmsghdr *nlh;
	u8 *payload;

	/* Never acquire ctrl_lock here: disable_irq() waits for this thread. */
	mutex_lock(&goodix_fp_nl_lock);
	if (!fp->peer)
		goto out;

	skb = nlmsg_new(GOODIX_FP_EVENT_SIZE, GFP_KERNEL);
	if (!skb)
		goto out;
	nlh = nlmsg_put(skb, 0, 0, 0, GOODIX_FP_EVENT_SIZE, 0);
	if (!nlh) {
		kfree_skb(skb);
		goto out;
	}

	memset(&NETLINK_CB(skb), 0, sizeof(NETLINK_CB(skb)));
	payload = nlmsg_data(nlh);
	memset(payload, 0, GOODIX_FP_EVENT_SIZE);
	payload[0] = GOODIX_FP_EVENT_IRQ;
	/* Nonblocking, with identity checked after the portid lookup. */
	netlink_unicast_peer(fp->nl_sock, skb, fp->portid, fp->peer);
out:
	mutex_unlock(&goodix_fp_nl_lock);
	return IRQ_HANDLED;
}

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
		dev_warn(dev, "fingerprint supply disable failed: %d\n", ret);
		/* A transient suspend error permits a later retry. */
		return -EAGAIN;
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

static void goodix_fp_disable_irq(struct goodix_fp *fp)
{
	if (!fp->irq_enabled)
		return;
	disable_irq(fp->irq);
	fp->irq_enabled = false;
}

static int goodix_fp_enable_irq(struct goodix_fp *fp)
{
	if (!fp->power_ref)
		return -EHOSTDOWN;
	if (!fp->irq_enabled) {
		enable_irq(fp->irq);
		fp->irq_enabled = true;
	}
	return 0;
}

static int goodix_fp_power_get(struct goodix_fp *fp)
{
	int ret;

	if (fp->power_ref)
		return 0;
	ret = pm_runtime_resume_and_get(fp->dev);
	if (ret < 0)
		return ret;
	fp->power_ref = true;
	return 0;
}

static int goodix_fp_power_put(struct goodix_fp *fp, bool retry)
{
	int ret;

	goodix_fp_disable_irq(fp);
	if (!fp->power_ref)
		return 0;

	/* put_sync_suspend drops the usage count even on failure. */
	ret = pm_runtime_put_sync_suspend(fp->dev);
	fp->power_ref = false;
	if (ret < 0 && retry) {
		pm_runtime_get_noresume(fp->dev);
		fp->power_ref = true;
	}
	return ret < 0 ? ret : 0;
}

static int goodix_fp_reset(struct goodix_fp *fp)
{
	bool restore_irq = fp->irq_enabled;

	if (!fp->power_ref)
		return -EHOSTDOWN;

	goodix_fp_disable_irq(fp);
	gpiod_set_value_cansleep(fp->reset, 1);
	usleep_range(3000, 3500);
	gpiod_set_value_cansleep(fp->reset, 0);
	usleep_range(3000, 3500);
	if (restore_irq)
		goodix_fp_enable_irq(fp);
	return 0;
}

static void goodix_fp_end_session(struct goodix_fp *fp)
{
	int ret;

	ret = goodix_fp_power_put(fp, false);
	if (ret)
		dev_warn(fp->dev, "fingerprint power-off failed: %d\n", ret);

	mutex_lock(&goodix_fp_nl_lock);
	goodix_fp_clear_peer(fp);
	put_pid(fp->owner);
	fp->owner = NULL;
	mutex_unlock(&goodix_fp_nl_lock);
	fp->opened = false;
}

static int goodix_fp_open(struct inode *inode, struct file *file)
{
	struct goodix_fp *fp = container_of(file->private_data,
					   struct goodix_fp, misc);
	int ret;

	mutex_lock(&fp->ctrl_lock);
	if (fp->dead || fp->opened) {
		ret = fp->dead ? -ENODEV : -EBUSY;
		goto out;
	}

	ret = nonseekable_open(inode, file);
	if (ret)
		goto out;
	ret = goodix_fp_power_get(fp);
	if (ret)
		goto out;

	mutex_lock(&goodix_fp_nl_lock);
	fp->owner = get_pid(task_tgid(current));
	fp->owner_uid = current_euid();
	mutex_unlock(&goodix_fp_nl_lock);

	fp->opened = true;
	kref_get(&fp->ref);
	file->private_data = fp;
	/* Legacy first open enables IRQ, but does not enable wake here. */
	goodix_fp_enable_irq(fp);
out:
	mutex_unlock(&fp->ctrl_lock);
	return ret;
}

static int goodix_fp_release(struct inode *inode, struct file *file)
{
	struct goodix_fp *fp = file->private_data;

	mutex_lock(&fp->ctrl_lock);
	if (!fp->dead)
		goodix_fp_end_session(fp);
	mutex_unlock(&fp->ctrl_lock);
	goodix_fp_put(fp);
	return 0;
}

static long goodix_fp_ioctl(struct file *file, unsigned int cmd,
			   unsigned long arg)
{
	struct goodix_fp *fp = file->private_data;
	void __user *ptr = (void __user *)arg;
	struct goodix_fp_chip_info info;
	u32 clock;
	long ret = 0;

	mutex_lock(&fp->ctrl_lock);
	if (fp->dead) {
		ret = -ENODEV;
		goto out;
	}

	/* The open file and registration are owned by the same thread group. */
	if (fp->owner != task_tgid(current) ||
	    !uid_eq(fp->owner_uid, current_euid())) {
		ret = -EPERM;
		goto out;
	}

	switch (cmd) {
	case GOODIX_FP_INIT:
		ret = put_user((u8)GOODIX_FP_NETLINK, (u8 __user *)ptr);
		break;
	case GOODIX_FP_EXIT:
		/* Keep the open power reference but disarm notifications. */
		goodix_fp_disable_irq(fp);
		mutex_lock(&goodix_fp_nl_lock);
		goodix_fp_clear_peer(fp);
		mutex_unlock(&goodix_fp_nl_lock);
		break;
	case GOODIX_FP_RESET:
		ret = goodix_fp_reset(fp);
		break;
	case GOODIX_FP_ENABLE_IRQ:
		ret = goodix_fp_enable_irq(fp);
		break;
	case GOODIX_FP_DISABLE_IRQ:
		goodix_fp_disable_irq(fp);
		break;
	case GOODIX_FP_ENABLE_SPI_CLK:
		/* The downstream platform-bus build has no AP clock control. */
		ret = get_user(clock, (u32 __user *)ptr);
		(void)clock;
		break;
	case GOODIX_FP_DISABLE_SPI_CLK:
		break;
	case GOODIX_FP_ENABLE_POWER:
		ret = goodix_fp_power_get(fp);
		break;
	case GOODIX_FP_DISABLE_POWER:
		ret = goodix_fp_power_put(fp, true);
		break;
	case GOODIX_FP_CHIP_INFO:
		/* Downstream consumes metadata but neither verifies nor returns it. */
		if (copy_from_user(&info, ptr, sizeof(info)))
			ret = -EFAULT;
		break;
	case GOODIX_FP_INPUT_KEY:
	case GOODIX_FP_SLEEP:
	case GOODIX_FP_GET_FW_INFO:
	case GOODIX_FP_REMOVE:
	case GOODIX_FP_NAV:
		/* No synthetic input, firmware replies or TEE commands. */
		ret = -EOPNOTSUPP;
		break;
	default:
		ret = -ENOTTY;
		break;
	}
out:
	mutex_unlock(&fp->ctrl_lock);
	return ret;
}

static const struct file_operations goodix_fp_fops = {
	.owner = THIS_MODULE,
	.open = goodix_fp_open,
	.release = goodix_fp_release,
	.unlocked_ioctl = goodix_fp_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = compat_ptr_ioctl,
#endif
};

static int goodix_fp_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct goodix_fp *fp;
	int ret;

	fp = kzalloc(sizeof(*fp), GFP_KERNEL);
	if (!fp)
		return -ENOMEM;

	kref_init(&fp->ref);
	mutex_init(&fp->ctrl_lock);
	ret = devm_add_action_or_reset(dev, goodix_fp_put, fp);
	if (ret)
		return ret;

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

	/* No power vote, reset pulse or armed IRQ at probe time. */
	ret = pm_runtime_set_suspended(dev);
	if (ret)
		return ret;

	ret = devm_pm_runtime_enable(dev);
	if (ret)
		return ret;

	ret = devm_request_threaded_irq(dev, fp->irq, NULL, goodix_fp_irq_thread,
					IRQF_ONESHOT | IRQF_NO_AUTOEN,
					dev_name(dev), fp);
	if (ret)
		return ret;

	ret = goodix_fp_nl_start(fp);
	if (ret)
		return ret;
	ret = devm_add_action_or_reset(dev, goodix_fp_nl_stop, fp);
	if (ret)
		return ret;

	fp->misc.minor = MISC_DYNAMIC_MINOR;
	fp->misc.name = "goodix_fp";
	fp->misc.fops = &goodix_fp_fops;
	fp->misc.parent = dev;
	/* Default root-only; retain the existing Android ueventd policy. */
	fp->misc.mode = 0600;
	return misc_register(&fp->misc);
}

static void goodix_fp_remove(struct platform_device *pdev)
{
	struct goodix_fp *fp = platform_get_drvdata(pdev);

	/* Serialize against misc_open before invalidating devm resources. */
	misc_deregister(&fp->misc);
	mutex_lock(&fp->ctrl_lock);
	fp->dead = true;
	if (fp->opened)
		goodix_fp_end_session(fp);
	mutex_unlock(&fp->ctrl_lock);
	/* devres releases the endpoint, IRQ and PM resources before the base ref. */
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
	.remove = goodix_fp_remove,
	.driver = {
		.name = "goodix-fp-platform",
		.of_match_table = goodix_fp_of_match,
		.pm = &goodix_fp_pm_ops,
	},
};
module_platform_driver(goodix_fp_driver);

MODULE_DESCRIPTION("Lenovo Zippo Goodix TEE fingerprint platform companion");
MODULE_LICENSE("GPL");
