/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _ZIPPO_TAVIL_LINKS_H_
#define _ZIPPO_TAVIL_LINKS_H_

#include <sound/soc.h>

/*
 * The future card driver must supply real Tavil init/unwind. The fixed
 * SLIM0 backend operations are provided here, but no link may be
 * registered before codec map initialization and the DSP/codec lifetimes
 * are implemented.
 */
struct zippo_tavil_link_ops {
	int (*rx_init)(struct snd_soc_pcm_runtime *rtd);
	void (*rx_exit)(struct snd_soc_pcm_runtime *rtd);
};

/* Initial RX map/AFE, bind-time DAPM and explicit APR-only recovery. */
int zippo_tavil_rx_init(struct snd_soc_pcm_runtime *rtd);
void zippo_tavil_rx_exit(struct snd_soc_pcm_runtime *rtd);
/* Call after RX init; abort the full bind on failure, no partial retry. */
int zippo_tavil_prepare_dapm(struct snd_soc_pcm_runtime *rtd);
/* APR-only replay with an AFE recovery epoch; caller owns quiesce/lifetime. */
int zippo_tavil_recover_afe(struct snd_soc_pcm_runtime *rtd, u64 epoch);
int zippo_tavil_slim0_direction(struct snd_soc_pcm_runtime *rtd);

int zippo_tavil_slim0_fixup(struct snd_soc_pcm_runtime *rtd,
			    struct snd_pcm_hw_params *params);
extern const struct snd_soc_ops zippo_tavil_slim0_ops;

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
