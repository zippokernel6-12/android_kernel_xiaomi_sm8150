/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _ZIPPO_AFE_TRANSPORT_H_
#define _ZIPPO_AFE_TRANSPORT_H_

#include <linux/types.h>

#ifdef CONFIG_ZIPPO_AUDIO_MACHINE_LINKS
/* Event bookkeeping only; no synchronous DSP I/O or card callbacks. */
void zippo_afe_apr_event(bool up);
void zippo_afe_apr_channel_event(bool up);
void zippo_afe_apr_reset_work_begin(void);
void zippo_afe_apr_reset_work_end(bool ok);
#endif

#endif
