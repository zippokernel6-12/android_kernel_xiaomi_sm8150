// SPDX-License-Identifier: GPL-2.0-only
#ifndef _ZIPPO612TRANSPORT_H
#define _ZIPPO612TRANSPORT_H

#define CONFIG_MSM_QDSP6_APRV2_RPMSG 1
#define CONFIG_MSM_QDSP6_SSR 1
#define CONFIG_MSM_QDSP6_NOTIFIER 1
#define CONFIG_MSM_ADSP_LOADER 1
#ifdef CONFIG_ZIPPO_AUDIO_QDSP6
#define CONFIG_SND_SOC_MSM_QDSP6V2_INTF 1
#endif
#include "../compat/include/audio_compat.h"

#endif
