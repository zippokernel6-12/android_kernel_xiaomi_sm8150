/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _ZIPPO_AFE_TRANSPORT_H_
#define _ZIPPO_AFE_TRANSPORT_H_

#include <linux/types.h>

#ifdef CONFIG_ZIPPO_AUDIO_MACHINE_LINKS
struct notifier_block;
/* Atomic listener only queues work; unregister before freeing it. */
int zippo_afe_register_recovery_notifier(struct notifier_block *nb);
int zippo_afe_unregister_recovery_notifier(struct notifier_block *nb);
/* Event bookkeeping only; no synchronous DSP I/O. */
void zippo_afe_apr_event(bool up);
void zippo_afe_apr_channel_event(bool up);
void zippo_afe_apr_reset_work_begin(void);
void zippo_afe_apr_reset_work_end(bool ok);
#endif

#endif
