// SPDX-License-Identifier: GPL-2.0-only
/*
 * Copyright (c) 2017, 2019-2020 The Linux Foundation. All rights reserved.
 */

#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/of.h>
#include "q6_init.h"

#ifdef CONFIG_ZIPPO_AUDIO_QDSP6
/*
 * The legacy init routines register misc devices and debug interfaces
 * even if their platform devices never probe. On Zippo do not run
 * them unless the board explicitly makes the APR/ION path available.
 */
static bool __init zippo_q6_available(void)
{
	struct device_node *apr, *child;

	if (!of_machine_is_compatible("lenovo,zippo"))
		return false;

	for_each_compatible_node(apr, NULL, "qcom,msm-audio-apr") {
		if (!of_device_is_available(apr))
			continue;

		for_each_available_child_of_node(apr, child) {
			if (!of_device_is_compatible(child, "qcom,msm-audio-ion"))
				continue;
			of_node_put(child);
			of_node_put(apr);
			return true;
		}
	}
	return false;
}
#endif

static int __init audio_q6_init(void)
{
#ifdef CONFIG_ZIPPO_AUDIO_QDSP6
	if (!zippo_q6_available())
		return 0;
#endif
	adsp_err_init();
	audio_cal_init();
	rtac_init();
	adm_init();
	afe_init();
	spk_params_init();
	q6asm_init();
	q6lsm_init();
	voice_init();
	core_init();
	msm_audio_ion_init();
	audio_slimslave_init();
	avtimer_init();
#if defined(CONFIG_MSM_CSPL)
	crus_sp_init();
#endif
	msm_mdf_init();
	voice_mhi_init();
	digital_cdc_rsc_mgr_init();
	return 0;
}

static void __exit audio_q6_exit(void)
{
	digital_cdc_rsc_mgr_exit();
	msm_mdf_exit();
#if defined(CONFIG_MSM_CSPL)
	crus_sp_exit();
#endif
	avtimer_exit();
	audio_slimslave_exit();
	msm_audio_ion_exit();
	core_exit();
	voice_exit();
	q6lsm_exit();
	q6asm_exit();
	afe_exit();
	spk_params_exit();
	adm_exit();
	rtac_exit();
	audio_cal_exit();
	adsp_err_exit();
	voice_mhi_exit();
}

module_init(audio_q6_init);
module_exit(audio_q6_exit);
MODULE_DESCRIPTION("Q6 module");
MODULE_LICENSE("GPL v2");
