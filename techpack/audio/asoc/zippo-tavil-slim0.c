// SPDX-License-Identifier: GPL-2.0-only
/* Inactive Lenovo Zippo Tavil SLIMbus 0 backend operations. */
#include <linux/errno.h>
#include <linux/string.h>
#include <sound/pcm_params.h>
#include <sound/soc.h>
#include <dsp/q6afe-v2.h>
#include "msm-pcm-routing-v2.h"
#include "zippo-tavil-links.h"

#define ZIPPO_SLIM0_RATE 48000
#define ZIPPO_SLIM0_CHANNELS 1
#define ZIPPO_SLIM0_FORMAT SNDRV_PCM_FORMAT_S16_LE

/*
 * Lenovo's Tavil map contains 16 TX (128-143) and eight RX (144-151)
 * channels. Allocate room for the full map, not just the requested
 * mono stream. Ordinary TX1 must not select reserved MAD TX13 or
 * the other high ports unsupported by tavil_set_decimator_rate().
 */
#define ZIPPO_TAVIL_TX_SLOTS 16
#define ZIPPO_TAVIL_RX_SLOTS 8
#define ZIPPO_TAVIL_TX_FIRST 128
#define ZIPPO_TAVIL_TX_LAST 139
#define ZIPPO_TAVIL_RX_FIRST 144
#define ZIPPO_TAVIL_RX_LAST 151

int zippo_tavil_slim0_direction(struct snd_soc_pcm_runtime *rtd)
{
	struct snd_soc_dai *cpu, *codec;

	if (!rtd || !rtd->dai_link || !rtd->dais ||
	    rtd->dai_link->num_cpus != 1 || rtd->dai_link->num_codecs != 1)
		return -EINVAL;

	cpu = snd_soc_rtd_to_cpu(rtd, 0);
	codec = snd_soc_rtd_to_codec(rtd, 0);
	if (!cpu || !cpu->driver || !codec || !codec->driver ||
	    !codec->driver->name)
		return -EINVAL;

	switch (rtd->dai_link->id) {
	case MSM_BACKEND_DAI_SLIMBUS_0_RX:
		if (cpu->id == SLIMBUS_0_RX &&
		    !strcmp(codec->driver->name, "tavil_rx1"))
			return SNDRV_PCM_STREAM_PLAYBACK;
		break;
	case MSM_BACKEND_DAI_SLIMBUS_0_TX:
		if (cpu->id == SLIMBUS_0_TX &&
		    !strcmp(codec->driver->name, "tavil_tx1"))
			return SNDRV_PCM_STREAM_CAPTURE;
		break;
	}
	return -EINVAL;
}

int zippo_tavil_slim0_fixup(struct snd_soc_pcm_runtime *rtd,
			    struct snd_pcm_hw_params *params)
{
	struct snd_interval *rate, *channels;
	struct snd_mask *format;
	int direction = zippo_tavil_slim0_direction(rtd);

	if (direction < 0)
		return direction;
	if (!params)
		return -EINVAL;

	/* Fixed initial values of both Lenovo SLIM0 backend configurations. */
	rate = hw_param_interval(params, SNDRV_PCM_HW_PARAM_RATE);
	*rate = (struct snd_interval) {
		.min = ZIPPO_SLIM0_RATE, .max = ZIPPO_SLIM0_RATE, .integer = 1,
	};
	channels = hw_param_interval(params, SNDRV_PCM_HW_PARAM_CHANNELS);
	*channels = (struct snd_interval) {
		.min = ZIPPO_SLIM0_CHANNELS, .max = ZIPPO_SLIM0_CHANNELS,
		.integer = 1,
	};
	format = hw_param_mask(params, SNDRV_PCM_HW_PARAM_FORMAT);
	snd_mask_none(format);
	snd_mask_set_format(format, ZIPPO_SLIM0_FORMAT);
	return 0;
}

/*
 * Both FEs and BEs must reject new stream activity while the AFE batch
 * is invalid. The readiness check only takes the AFE spinlock, so
 * START/RESUME/PAUSE_RELEASE can use it in atomic trigger context.
 * Never block STOP/SUSPEND/PAUSE_PUSH or cleanup on DSP readiness.
 */
static int zippo_tavil_stream_gate(struct snd_pcm_substream *substream)
{
	struct snd_soc_pcm_runtime *rtd;

	if (!substream ||
	    (substream->stream != SNDRV_PCM_STREAM_PLAYBACK &&
	     substream->stream != SNDRV_PCM_STREAM_CAPTURE))
		return -EINVAL;
	rtd = snd_soc_substream_to_rtd(substream);
	if (!rtd || !snd_soc_card_is_instantiated(rtd->card))
		return -ENODEV;

	return zippo_afe_tavil_is_configured() ? 0 : -ENETRESET;
}

static int zippo_tavil_stream_trigger(struct snd_pcm_substream *substream,
				    int cmd)
{
	switch (cmd) {
	case SNDRV_PCM_TRIGGER_START:
	case SNDRV_PCM_TRIGGER_RESUME:
	case SNDRV_PCM_TRIGGER_PAUSE_RELEASE:
		return zippo_tavil_stream_gate(substream);
	case SNDRV_PCM_TRIGGER_STOP:
	case SNDRV_PCM_TRIGGER_SUSPEND:
	case SNDRV_PCM_TRIGGER_PAUSE_PUSH:
		return 0;
	default:
		return -EINVAL;
	}
}

static int zippo_tavil_fe_hw_params(struct snd_pcm_substream *substream,
				   struct snd_pcm_hw_params *params)
{
	if (!params)
		return -EINVAL;
	return zippo_tavil_stream_gate(substream);
}

const struct snd_soc_ops zippo_tavil_fe_ops = {
	.startup = zippo_tavil_stream_gate,
	.shutdown = zippo_tavil_stream_closed,
	.hw_params = zippo_tavil_fe_hw_params,
	.prepare = zippo_tavil_stream_gate,
	.trigger = zippo_tavil_stream_trigger,
};

static int zippo_tavil_slim0_hw_params(struct snd_pcm_substream *substream,
				       struct snd_pcm_hw_params *params)
{
	struct snd_soc_pcm_runtime *rtd;
	struct snd_soc_dai *cpu, *codec;
	unsigned int tx[ZIPPO_TAVIL_TX_SLOTS] = {};
	unsigned int rx[ZIPPO_TAVIL_RX_SLOTS] = {};
	unsigned int tx_num = 0, rx_num = 0;
	int direction, ret;

	if (!substream || !params)
		return -EINVAL;
	rtd = snd_soc_substream_to_rtd(substream);
	direction = zippo_tavil_slim0_direction(rtd);
	if (direction < 0)
		return direction;
	if (substream->stream != direction ||
	    params_rate(params) != ZIPPO_SLIM0_RATE ||
	    params_channels(params) != ZIPPO_SLIM0_CHANNELS ||
	    params_format(params) != ZIPPO_SLIM0_FORMAT)
		return -EINVAL;
	ret = zippo_tavil_stream_gate(substream);
	if (ret)
		return ret;

	cpu = snd_soc_rtd_to_cpu(rtd, 0);
	codec = snd_soc_rtd_to_codec(rtd, 0);
	ret = snd_soc_dai_get_channel_map(codec, &tx_num, tx, &rx_num, rx);
	if (ret)
		return ret;

	/*
	 * Use the real codec DAPM-selected channel, never a fabricated
	 * slot. Tavil consumes its whole selected list; a multi-channel
	 * list cannot be silently truncated to the fixed mono backend.
	 * An empty or incompatible map must prevent Q6 port configuration.
	 */
	if (direction == SNDRV_PCM_STREAM_PLAYBACK) {
		if (tx_num || rx_num != ZIPPO_SLIM0_CHANNELS ||
		    rx[0] < ZIPPO_TAVIL_RX_FIRST || rx[0] > ZIPPO_TAVIL_RX_LAST)
			return -EINVAL;
		return snd_soc_dai_set_channel_map(cpu, 0, NULL, rx_num, rx);
	}

	if (rx_num || tx_num != ZIPPO_SLIM0_CHANNELS ||
	    tx[0] < ZIPPO_TAVIL_TX_FIRST || tx[0] > ZIPPO_TAVIL_TX_LAST)
		return -EINVAL;
	return snd_soc_dai_set_channel_map(cpu, tx_num, tx, 0, NULL);
}

const struct snd_soc_ops zippo_tavil_slim0_ops = {
	.startup = zippo_tavil_stream_gate,
	.shutdown = zippo_tavil_stream_closed,
	.hw_params = zippo_tavil_slim0_hw_params,
	.prepare = zippo_tavil_stream_gate,
	.trigger = zippo_tavil_stream_trigger,
};
