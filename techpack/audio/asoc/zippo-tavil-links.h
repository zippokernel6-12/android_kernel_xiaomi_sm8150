/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _ZIPPO_TAVIL_LINKS_H_
#define _ZIPPO_TAVIL_LINKS_H_

#include <sound/soc.h>

/*
 * The future card driver must supply real Tavil init/unwind, parameter
 * fixup and SLIMbus channel-map operations. No link may be registered
 * before those operations and the DSP/codec lifetimes are implemented.
 */
struct zippo_tavil_link_ops {
	int (*rx_init)(struct snd_soc_pcm_runtime *rtd);
	void (*rx_exit)(struct snd_soc_pcm_runtime *rtd);
	int (*be_fixup)(struct snd_soc_pcm_runtime *rtd,
			struct snd_pcm_hw_params *params);
	const struct snd_soc_ops *be_ops;
};

/*
 * Prepare per-device links, not a registered card. On success, the
 * links and OF references belong to devres; on failure none are retained.
 * The caller must register/unregister the card within that lifetime.
 */
int zippo_tavil_prepare_links(struct device *dev,
			      const struct zippo_tavil_link_ops *ops,
			      struct snd_soc_dai_link **links,
			      unsigned int *num_links);

#endif
