// SPDX-License-Identifier: GPL-2.0-only
/* Initial, inactive Lenovo Zippo Tavil link profile. */
#include <linux/device.h>
#include <linux/err.h>
#include <linux/errno.h>
#include <linux/of.h>
#include <linux/module.h>
#include <linux/jiffies.h>
#include <linux/notifier.h>
#include <linux/spinlock.h>
#include <linux/workqueue.h>
#include <dsp/q6afe-v2.h>
#include <dsp/zippo-afe-transport.h>
#include <linux/string.h>
#include <sound/soc.h>
#include "msm-pcm-routing-v2.h"
#include "zippo-tavil-links.h"

enum zippo_link_index {
	ZIPPO_MEDIA1,
	ZIPPO_MEDIA2,
	ZIPPO_SLIM0_RX,
	ZIPPO_SLIM0_TX,
	ZIPPO_NUM_LINKS,
};

/*
 * Start with the two regular multimedia FEs and the direct Tavil SLIM0
 * path. The names, direction and routing IDs follow Lenovo's SM8150
 * card. Do not select hostless, USB, display, MI2S or amplifier links.
 */
static const struct snd_soc_dai_link zippo_link_templates[] = {
	[ZIPPO_MEDIA1] = {
		.name = "SM8150 Media1",
		.stream_name = "MultiMedia1",
		.id = MSM_FRONTEND_DAI_MULTIMEDIA1,
		.dynamic = 1,
		.dpcm_playback = 1,
		.dpcm_capture = 1,
		.trigger = { SND_SOC_DPCM_TRIGGER_POST,
			     SND_SOC_DPCM_TRIGGER_POST },
		.ignore_suspend = 1,
		.ignore_pmdown_time = 1,
	},
	[ZIPPO_MEDIA2] = {
		.name = "SM8150 Media2",
		.stream_name = "MultiMedia2",
		.id = MSM_FRONTEND_DAI_MULTIMEDIA2,
		.dynamic = 1,
		.dpcm_playback = 1,
		.dpcm_capture = 1,
		.trigger = { SND_SOC_DPCM_TRIGGER_POST,
			     SND_SOC_DPCM_TRIGGER_POST },
		.ignore_suspend = 1,
		.ignore_pmdown_time = 1,
	},
	[ZIPPO_SLIM0_RX] = {
		.name = LPASS_BE_SLIMBUS_0_RX,
		.stream_name = "Slimbus Playback",
		.id = MSM_BACKEND_DAI_SLIMBUS_0_RX,
		.no_pcm = 1,
		.dpcm_playback = 1,
		.ignore_suspend = 1,
		.ignore_pmdown_time = 1,
	},
	[ZIPPO_SLIM0_TX] = {
		.name = LPASS_BE_SLIMBUS_0_TX,
		.stream_name = "Slimbus Capture",
		.id = MSM_BACKEND_DAI_SLIMBUS_0_TX,
		.no_pcm = 1,
		.dpcm_capture = 1,
		.ignore_suspend = 1,
	},
};

#define ZIPPO_RECOVERY_DELAY_MS 100
#define ZIPPO_RECOVERY_RETRY_MS 250
#define ZIPPO_RECOVERY_ATTEMPTS 8

struct zippo_tavil_recovery {
	struct notifier_block notifier;
	struct delayed_work work;
	spinlock_t lock;
	struct snd_soc_pcm_runtime *rtd;
	unsigned int attempts;
};

struct zippo_link_set {
	struct snd_soc_dai_link links[ZIPPO_NUM_LINKS];
	struct snd_soc_dai_link_component cpus[ZIPPO_NUM_LINKS];
	struct snd_soc_dai_link_component codecs[ZIPPO_NUM_LINKS];
	struct snd_soc_dai_link_component platforms[ZIPPO_NUM_LINKS];
	struct zippo_tavil_recovery recovery;
};

static struct zippo_tavil_recovery *
zippo_tavil_rx_recovery(struct snd_soc_pcm_runtime *rtd)
{
	struct zippo_link_set *set;

	set = container_of(rtd->dai_link, struct zippo_link_set,
			   links[ZIPPO_SLIM0_RX]);
	return &set->recovery;
}

/*
 * An atomic ready notification or stream close replenishes a bounded
 * retry budget. The lock also excludes every enqueue after stop.
 */
static void zippo_tavil_queue_recovery(struct zippo_tavil_recovery *recovery)
{
	unsigned long flags;

	spin_lock_irqsave(&recovery->lock, flags);
	if (recovery->rtd) {
		recovery->attempts = ZIPPO_RECOVERY_ATTEMPTS;
		mod_delayed_work(system_freezable_wq, &recovery->work,
				 msecs_to_jiffies(ZIPPO_RECOVERY_DELAY_MS));
	}
	spin_unlock_irqrestore(&recovery->lock, flags);
}

static int zippo_tavil_recovery_event(struct notifier_block *nb,
				    unsigned long event, void *data)
{
	struct zippo_tavil_recovery *recovery;

	recovery = container_of(nb, struct zippo_tavil_recovery, notifier);
	zippo_tavil_queue_recovery(recovery);
	return NOTIFY_OK;
}

static void zippo_tavil_recovery_work(struct work_struct *work)
{
	struct zippo_tavil_recovery *recovery;
	struct snd_soc_pcm_runtime *rtd;
	unsigned long flags;
	u64 epoch;
	int ret;

	recovery = container_of(to_delayed_work(work),
				struct zippo_tavil_recovery, work);
	spin_lock_irqsave(&recovery->lock, flags);
	rtd = recovery->rtd;
	if (!rtd || !recovery->attempts) {
		spin_unlock_irqrestore(&recovery->lock, flags);
		return;
	}
	recovery->attempts--;
	spin_unlock_irqrestore(&recovery->lock, flags);

	/* Link exit joins this work before releasing the runtime. */
	if (!snd_soc_card_is_instantiated(rtd->card) ||
	    !rtd->card->snd_card ||
	    snd_power_get_state(rtd->card->snd_card) != SNDRV_CTL_POWER_D0) {
		ret = -EAGAIN;
	} else {
		ret = zippo_afe_capture_recovery_epoch(&epoch);
		if (!ret)
			ret = zippo_tavil_recover_afe(rtd, epoch);
	}

	/* An offline/new epoch needs a new readiness event, not polling. */
	if (ret != -EAGAIN && ret != -EBUSY)
		return;

	spin_lock_irqsave(&recovery->lock, flags);
	if (recovery->rtd && recovery->attempts)
		queue_delayed_work(system_freezable_wq, &recovery->work,
				   msecs_to_jiffies(ZIPPO_RECOVERY_RETRY_MS));
	spin_unlock_irqrestore(&recovery->lock, flags);
}

static void zippo_tavil_recovery_init(struct zippo_tavil_recovery *recovery)
{
	spin_lock_init(&recovery->lock);
	INIT_DELAYED_WORK(&recovery->work, zippo_tavil_recovery_work);
	recovery->notifier.notifier_call = zippo_tavil_recovery_event;
}

static int zippo_tavil_recovery_start(struct zippo_tavil_recovery *recovery,
				     struct snd_soc_pcm_runtime *rtd)
{
	unsigned long flags;
	int ret;

	spin_lock_irqsave(&recovery->lock, flags);
	if (recovery->rtd) {
		spin_unlock_irqrestore(&recovery->lock, flags);
		return -EBUSY;
	}
	recovery->rtd = rtd;
	spin_unlock_irqrestore(&recovery->lock, flags);

	ret = zippo_afe_register_recovery_notifier(&recovery->notifier);
	if (ret) {
		spin_lock_irqsave(&recovery->lock, flags);
		recovery->rtd = NULL;
		spin_unlock_irqrestore(&recovery->lock, flags);
		return ret;
	}

	/* Catch invalidation between graph init and notifier registration. */
	if (!zippo_afe_tavil_is_configured())
		zippo_tavil_queue_recovery(recovery);
	return 0;
}

static void zippo_tavil_recovery_stop(struct zippo_tavil_recovery *recovery,
				      struct snd_soc_pcm_runtime *rtd)
{
	unsigned long flags;

	spin_lock_irqsave(&recovery->lock, flags);
	if (recovery->rtd != rtd) {
		spin_unlock_irqrestore(&recovery->lock, flags);
		return;
	}
	recovery->rtd = NULL;
	recovery->attempts = 0;
	spin_unlock_irqrestore(&recovery->lock, flags);

	/* Unregister waits for in-flight atomic callbacks; no new enqueue. */
	zippo_afe_unregister_recovery_notifier(&recovery->notifier);
	cancel_delayed_work_sync(&recovery->work);
}

/*
 * ASoC does not call link exit when link init itself fails. If graph
 * or notifier setup fails after RX has acquired resources, unwind the
 * owner here and propagate the failure so the entire bind is destroyed.
 */
static int zippo_tavil_bind_rx(struct snd_soc_pcm_runtime *rtd)
{
	int ret;

	ret = zippo_tavil_rx_init(rtd);
	if (ret)
		return ret;

	ret = zippo_tavil_prepare_dapm(rtd);
	if (!ret)
		ret = zippo_tavil_recovery_start(zippo_tavil_rx_recovery(rtd), rtd);
	if (ret)
		zippo_tavil_rx_exit(rtd);
	return ret;
}

static void zippo_tavil_pre_exit_rx(struct snd_soc_pcm_runtime *rtd)
{
	zippo_tavil_recovery_stop(zippo_tavil_rx_recovery(rtd), rtd);
}

static void zippo_tavil_unbind_rx(struct snd_soc_pcm_runtime *rtd)
{
	/* Also handles failures after link init but before rtd->initialized. */
	zippo_tavil_pre_exit_rx(rtd);
	zippo_tavil_rx_exit(rtd);
}

void zippo_tavil_stream_closed(struct snd_pcm_substream *substream)
{
	struct snd_soc_pcm_runtime *rtd = snd_soc_substream_to_rtd(substream);
	struct snd_soc_card *card = rtd->card;
	struct zippo_link_set *set;

	if (!snd_soc_card_is_instantiated(card) ||
	    zippo_afe_tavil_is_configured())
		return;
	/* All four callbacks belong to the same constructed link array. */
	if (!card->dai_link || card->num_links != ZIPPO_NUM_LINKS ||
	    card->dai_link[ZIPPO_SLIM0_RX].init != zippo_tavil_bind_rx)
		return;
	set = container_of(card->dai_link, struct zippo_link_set, links[0]);
	zippo_tavil_queue_recovery(&set->recovery);
}

static bool zippo_node_available(struct device_node *np)
{
	struct device_node *node, *parent;

	/* of_device_is_available() checks only the node itself. */
	for (node = of_node_get(np); node; node = parent) {
		if (!of_device_is_available(node)) {
			of_node_put(node);
			return false;
		}
		parent = of_get_parent(node);
		of_node_put(node);
	}
	return true;
}

static bool zippo_parent_compatible(struct device_node *np,
				    const char *compatible)
{
	struct device_node *parent = of_get_parent(np);
	bool matches = parent && of_device_is_compatible(parent, compatible);

	of_node_put(parent);
	return matches;
}

static void zippo_put_node(void *data)
{
	of_node_put(data);
}

/*
 * Resolve one required legacy name/phandle pair without modifying any
 * static link data. Reject ambiguous names, mismatched array lengths,
 * the wrong provider/port and disabled ancestors; never fall back to
 * a different provider or fabricate a successful hardware operation.
 */
static struct device_node *
zippo_get_provider(struct device *dev, const char *names,
		   const char *phandles, const char *wanted,
		   const char *compatible, const char *parent_compatible,
		   const char *id_property, u32 expected_id)
{
	struct device_node *np = dev->of_node, *provider;
	const char *name;
	int count, index = -1, i, ret;
	u32 id;

	count = of_property_count_strings(np, names);
	if (count <= 0 ||
	    of_property_count_u32_elems(np, phandles) != count)
		return ERR_PTR(-EINVAL);

	for (i = 0; i < count; i++) {
		ret = of_property_read_string_index(np, names, i, &name);
		if (ret)
			return ERR_PTR(ret);
		if (!strcmp(name, wanted)) {
			if (index >= 0)
				return ERR_PTR(-EINVAL);
			index = i;
		}
	}
	if (index < 0)
		return ERR_PTR(-EINVAL);

	provider = of_parse_phandle(np, phandles, index);
	if (!provider)
		return ERR_PTR(-EINVAL);

	ret = -EINVAL;
	if (!of_device_is_compatible(provider, compatible))
		goto err;
	if (parent_compatible &&
	    !zippo_parent_compatible(provider, parent_compatible))
		goto err;
	if (id_property &&
	    (of_property_count_u32_elems(provider, id_property) != 1 ||
	     of_property_read_u32(provider, id_property, &id) ||
	     id != expected_id))
		goto err;

	ret = -ENODEV;
	if (!zippo_node_available(provider))
		goto err;

	ret = devm_add_action_or_reset(dev, zippo_put_node, provider);
	if (ret)
		return ERR_PTR(ret);
	return provider;

err:
	of_node_put(provider);
	return ERR_PTR(ret);
}

int zippo_tavil_prepare_links(struct device *dev,
			      struct snd_soc_dai_link **links,
			      unsigned int *num_links)
{
	struct device_node *pcm, *routing, *rx, *tx;
	struct zippo_link_set *set;
	void *group;
	int i, ret;

	if (!links || !num_links)
		return -EINVAL;
	*links = NULL;
	*num_links = 0;

	if (!dev || !dev->of_node ||
	    !of_machine_is_compatible("lenovo,zippo") ||
	    !of_device_is_compatible(dev->of_node,
				     "qcom,sm8150-asoc-snd-tavil") ||
	    !zippo_parent_compatible(dev->of_node, "qcom,msm-audio-apr") ||
	    !zippo_node_available(dev->of_node))
		return -ENODEV;
	if (of_property_read_bool(dev->of_node, "qcom,wcd-codec-absent"))
		return -EINVAL;

	group = devres_open_group(dev, NULL, GFP_KERNEL);
	if (!group)
		return -ENOMEM;
	set = devm_kzalloc(dev, sizeof(*set), GFP_KERNEL);
	if (!set) {
		ret = -ENOMEM;
		goto unwind;
	}

	pcm = zippo_get_provider(dev, "asoc-platform-names", "asoc-platform",
				 "msm-pcm-dsp.0", "qcom,msm-pcm-dsp",
				 NULL, "qcom,msm-pcm-dsp-id", 0);
	if (IS_ERR(pcm)) {
		ret = PTR_ERR(pcm);
		goto unwind;
	}
	routing = zippo_get_provider(dev, "asoc-platform-names",
				     "asoc-platform", "msm-pcm-routing",
				     "qcom,msm-pcm-routing", NULL, NULL, 0);
	if (IS_ERR(routing)) {
		ret = PTR_ERR(routing);
		goto unwind;
	}
	rx = zippo_get_provider(dev, "asoc-cpu-names", "asoc-cpu",
				"msm-dai-q6-dev.16384", "qcom,msm-dai-q6-dev",
				"qcom,msm-dai-q6",
				"qcom,msm-dai-q6-dev-id", SLIMBUS_0_RX);
	if (IS_ERR(rx)) {
		ret = PTR_ERR(rx);
		goto unwind;
	}
	tx = zippo_get_provider(dev, "asoc-cpu-names", "asoc-cpu",
				"msm-dai-q6-dev.16385", "qcom,msm-dai-q6-dev",
				"qcom,msm-dai-q6",
				"qcom,msm-dai-q6-dev-id", SLIMBUS_0_TX);
	if (IS_ERR(tx)) {
		ret = PTR_ERR(tx);
		goto unwind;
	}

	for (i = 0; i < ZIPPO_NUM_LINKS; i++) {
		set->links[i] = zippo_link_templates[i];
		set->links[i].cpus = &set->cpus[i];
		set->links[i].num_cpus = 1;
		set->links[i].codecs = &set->codecs[i];
		set->links[i].num_codecs = 1;
		set->links[i].platforms = &set->platforms[i];
		set->links[i].num_platforms = 1;
	}

	/* FE names identify individual DAIs on the multi-DAI platform. */
	set->cpus[ZIPPO_MEDIA1].dai_name = "MultiMedia1";
	set->cpus[ZIPPO_MEDIA2].dai_name = "MultiMedia2";
	for (i = ZIPPO_MEDIA1; i <= ZIPPO_MEDIA2; i++) {
		set->platforms[i].of_node = pcm;
		set->links[i].ops = &zippo_tavil_fe_ops;
		/* The normal DPCM FE dummy is not a physical codec. */
		set->codecs[i].name = "snd-soc-dummy";
		set->codecs[i].dai_name = "snd-soc-dummy-dai";
	}

	/* Q6 registers one DAI per SLIM0 provider. Tavil is an MFD child. */
	set->cpus[ZIPPO_SLIM0_RX].of_node = rx;
	set->cpus[ZIPPO_SLIM0_TX].of_node = tx;
	set->codecs[ZIPPO_SLIM0_RX].dai_name = "tavil_rx1";
	set->codecs[ZIPPO_SLIM0_TX].dai_name = "tavil_tx1";
	set->links[ZIPPO_SLIM0_RX].init = zippo_tavil_bind_rx;
	set->links[ZIPPO_SLIM0_RX].pre_exit = zippo_tavil_pre_exit_rx;
	set->links[ZIPPO_SLIM0_RX].exit = zippo_tavil_unbind_rx;
	for (i = ZIPPO_SLIM0_RX; i <= ZIPPO_SLIM0_TX; i++) {
		set->codecs[i].name = "tavil_codec";
		set->platforms[i].of_node = routing;
		set->links[i].be_hw_params_fixup = zippo_tavil_slim0_fixup;
		set->links[i].ops = &zippo_tavil_slim0_ops;
	}

	zippo_tavil_recovery_init(&set->recovery);
	devres_remove_group(dev, group);
	*links = set->links;
	*num_links = ZIPPO_NUM_LINKS;
	return 0;

unwind:
	devres_release_group(dev, group);
	return ret;
}

/*
 * Build only the inactive Zippo card. The link array embeds recovery
 * state, so the card must keep the original array through unbind.
 * RX init owns the validated DAPM routes. Do not parse them twice.
 */
int zippo_tavil_prepare_card(struct device *dev, struct snd_soc_card **out)
{
	struct snd_soc_card *card;
	const char *model;
	unsigned int count;
	void *group;
	int ret;

	if (!out)
		return -EINVAL;
	*out = NULL;
	if (!dev || !dev->of_node || !zippo_node_available(dev->of_node))
		return -ENODEV;
	if (of_property_count_strings(dev->of_node, "qcom,model") != 1 ||
	    of_property_read_string(dev->of_node, "qcom,model", &model) ||
	    strcmp(model, "sm8150-tavil-snd-card"))
		return -EINVAL;

	group = devres_open_group(dev, NULL, GFP_KERNEL);
	if (!group)
		return -ENOMEM;
	card = devm_kzalloc(dev, sizeof(*card), GFP_KERNEL);
	if (!card) {
		ret = -ENOMEM;
		goto unwind;
	}
	ret = zippo_tavil_prepare_links(dev, &card->dai_link, &count);
	if (ret)
		goto unwind;
	if (!card->dai_link || count != ZIPPO_NUM_LINKS) {
		ret = -EINVAL;
		goto unwind;
	}

	card->dev = dev;
	card->owner = THIS_MODULE;
	card->name = "sm8150-tavil-snd-card";
	card->num_links = count;
	devres_remove_group(dev, group);
	*out = card;
	return 0;

unwind:
	devres_release_group(dev, group);
	return ret;
}
