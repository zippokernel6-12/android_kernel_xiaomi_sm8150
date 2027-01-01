#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host mock tests of the actual Zippo AFE bookkeeping and CORE reply state."""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]


def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


PRE = r"""#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#define CONFIG_ZIPPO_AUDIO_QDSP6 1
#define CONFIG_ZIPPO_AUDIO_MACHINE_LINKS 1
typedef uint32_t u32;
typedef uint64_t u64;
#define BIT(x) (1UL << (x))
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define EXPORT_SYMBOL(x)
#define DEFINE_MUTEX(x) int x
#define DEFINE_SPINLOCK(x) int x
#define mutex_lock(p) do { assert(!*(p)); ++*(p); } while (0)
#define mutex_unlock(p) do { assert(*(p)==1); --*(p); } while (0)
#define spin_lock_irqsave(p,f) do { (f)=0; mutex_lock(p); } while (0)
#define spin_unlock_irqrestore(p,f) do { (void)(f); mutex_unlock(p); } while (0)
#define WRITE_ONCE(x,v) ((x)=(v))
#define READ_ONCE(x) (x)
#define ADSP_MODULES_READY_AVS_STATE 5
struct { u32 param; } q6core_lcl;
enum afe_config_type {
 AFE_SLIMBUS_SLAVE_PORT_CONFIG, AFE_SLIMBUS_SLAVE_CONFIG,
 AFE_CDC_REGISTERS_CONFIG, AFE_AANC_VERSION, AFE_CDC_CLIP_REGISTERS_CONFIG,
 AFE_CLIP_BANK_SEL, AFE_CDC_REGISTER_PAGE_CONFIG, AFE_MAX_CONFIG_TYPES
};
struct afe_param_cdc_reg_cfg_data { u32 num_registers; void *reg_data; };
struct afe_param_cdc_reg_page_cfg { int dummy; };
struct afe_param_cdc_slimbus_slave_cfg { int dummy; };
struct afe_param_id_cdc_aanc_version { int dummy; };
static bool dsp_ready;
static int calls, fail_at, reset_at, clear_at;
static bool reset_on_query;
static enum afe_config_type sent[8];
"""
MOCK = r"""
static bool q6core_is_adsp_ready(void)
{
 if (reset_on_query) { zippo_afe_reset_begin(); zippo_afe_reset_end(); }
 return dsp_ready;
}
static int afe_send_config(enum afe_config_type type, void *data, int arg)
{
 assert(data && !arg);
 assert(!zippo_afe_config_lock && zippo_afe_submit_lock);
 if (BIT(type) & ZIPPO_AFE_TAVIL_MASK) assert(!zippo_afe_tavil_valid);
 assert(calls<8);
 sent[calls++]=type;
 if (calls==reset_at) { zippo_afe_reset_begin(); zippo_afe_reset_end(); }
 if (calls==clear_at) zippo_afe_invalidate(BIT(AFE_CDC_REGISTERS_CONFIG));
 if (calls==fail_at) return -EIO;
 return 0;
}
"""
TESTS = r"""
static void core_tests(void)
{
 u32 epoch, token, old;
 token=zippo_core_begin_state(&epoch);
 assert(!zippo_core_state_done(epoch));
 zippo_core_receive_state(token+1, 5);
 assert(!zippo_core_state_done(epoch));
 zippo_core_receive_state(token, 4);
 assert(zippo_core_state_done(epoch));
 zippo_core_receive_state(token, 5); /* duplicate must not override first */
 assert(!zippo_core_finish_state(epoch,true));
 old=token;
 token=zippo_core_begin_state(&epoch);
 zippo_core_receive_state(old,5);
 assert(!zippo_core_state_done(epoch));
 zippo_core_receive_state(token,5);
 assert(zippo_core_finish_state(epoch,true));
 token=zippo_core_begin_state(&epoch);
 zippo_core_receive_state(token,5);
 zippo_core_reset_state();
 assert(zippo_core_state_done(epoch));
 assert(!zippo_core_finish_state(epoch,true));
 token=zippo_core_begin_state(&epoch);
 assert(!zippo_core_finish_state(epoch,false));
 zippo_core_receive_state(token,5);
 assert(!zippo_core_state_reply && !q6core_lcl.param);
 assert(!zippo_core_state_lock);
}
int main(void)
{
 int data=0;
 u64 ticket, newer;
 struct afe_param_cdc_reg_cfg_data regs={1,&data};
 struct afe_param_cdc_reg_page_cfg pg={0};
 struct afe_param_cdc_slimbus_slave_cfg slave={0};
 struct afe_param_id_cdc_aanc_version aanc={0};
 struct zippo_afe_tavil_config cfg={&regs,&pg,&slave,&aanc};
 struct zippo_afe_tavil_config invalid=cfg;
 static const enum afe_config_type order[]={AFE_CDC_REGISTERS_CONFIG,
  AFE_CDC_REGISTER_PAGE_CONFIG, AFE_SLIMBUS_SLAVE_CONFIG, AFE_AANC_VERSION};
 core_tests();
 zippo_q6core_initialized=true; /* source extraction also includes its static guard */
 assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && !calls);
 assert(afe_set_config(AFE_CDC_REGISTERS_CONFIG,&regs,0)==-ENETRESET);
 zippo_afe_set_live(true);
 invalid.aanc=NULL;
 assert(zippo_afe_apply_tavil_config(&invalid)==-EINVAL && !calls);
 assert(afe_set_config(-1,&regs,0)==-EINVAL && !calls);
 assert(afe_set_config(AFE_MAX_CONFIG_TYPES,&regs,0)==-EINVAL);
 assert(afe_set_config(AFE_CDC_REGISTERS_CONFIG,NULL,0)==-EINVAL);
 assert(!afe_has_config(-1) && !afe_has_config(AFE_MAX_CONFIG_TYPES));
 assert(zippo_afe_apply_tavil_config(&cfg)==-EAGAIN && !calls);
 dsp_ready=true;
 zippo_afe_reset_begin(); zippo_afe_reset_begin();
 assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && !calls);
 zippo_afe_reset_end();
 assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && !calls);
 zippo_afe_reset_end();
 reset_on_query=true;
 assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && !calls);
 reset_on_query=false;
 for(int i=1;i<=4;i++){
  calls=0; fail_at=i;
  assert(zippo_afe_apply_tavil_config(&cfg)==-EIO && calls==i);
  assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
  for(int j=0;j<calls;j++) assert(sent[j]==order[j]);
 }
 fail_at=0;
 for(int i=1;i<=4;i++){
  calls=0; reset_at=i;
  assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && calls==i);
  assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
 }
 reset_at=0;
 for(int i=1;i<=4;i++){
  calls=0; clear_at=i;
  assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && calls==i);
  assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
 }
 clear_at=0; calls=0;
 assert(!zippo_afe_apply_tavil_config(&cfg) && calls==4);
 assert(zippo_afe_tavil_is_configured());
 for(int i=0;i<4;i++) assert(sent[i]==order[i] && afe_has_config(order[i]));
 assert(!afe_set_config(AFE_SLIMBUS_SLAVE_PORT_CONFIG,&data,0));
 assert(zippo_afe_tavil_is_configured());
 assert(!afe_set_config(AFE_CDC_REGISTERS_CONFIG,&regs,0));
 assert(!zippo_afe_tavil_is_configured());
 zippo_afe_clear_tavil_config();
 assert(afe_configured_cmd==BIT(AFE_SLIMBUS_SLAVE_PORT_CONFIG));
 calls=0;
 assert(!zippo_afe_apply_tavil_config(&cfg));
 zippo_afe_reset_begin();
 assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
 zippo_afe_reset_end();
 calls=0; reset_at=1;
 assert(afe_set_config(AFE_CDC_REGISTERS_CONFIG,&regs,0)==-ENETRESET && !afe_configured_cmd);
 reset_at=0; calls=0;
 assert(!zippo_afe_apply_tavil_config(&cfg));
 /* A recovery ticket is only issued for a live, invalid batch. */
 assert(zippo_afe_capture_recovery_epoch(NULL)==-EINVAL);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-EALREADY);
 zippo_afe_reset_begin();
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 zippo_afe_reset_end();
 assert(!zippo_afe_capture_recovery_epoch(&ticket));
 zippo_afe_reset_begin(); zippo_afe_reset_end();
 assert(!zippo_afe_capture_recovery_epoch(&newer) && newer!=ticket);
 calls=0;
 assert(zippo_afe_reapply_tavil_config(&cfg,ticket)==-ESTALE && !calls);
 dsp_ready=false;
 assert(zippo_afe_reapply_tavil_config(&cfg,newer)==-EAGAIN && !calls);
 dsp_ready=true;
 fail_at=2;
 assert(zippo_afe_reapply_tavil_config(&cfg,newer)==-EIO && calls==2);
 assert(!zippo_afe_tavil_configured_in_epoch(newer));
 calls=0; fail_at=0;
 assert(!zippo_afe_reapply_tavil_config(&cfg,newer) && calls==4);
 assert(zippo_afe_tavil_configured_in_epoch(newer));
 assert(!zippo_afe_tavil_configured_in_epoch(ticket));
 assert(zippo_afe_reapply_tavil_config(&cfg,newer)==-EALREADY && calls==4);
 assert(zippo_afe_reapply_tavil_config(&cfg,ticket)==-ESTALE && calls==4);
 assert(zippo_afe_tavil_is_configured());
 /* A normal Tavil write also supersedes any queued recovery. */
 assert(!afe_set_config(AFE_CDC_REGISTERS_CONFIG,&regs,0));
 assert(!zippo_afe_capture_recovery_epoch(&ticket) && ticket!=newer);
 calls=0;
 assert(zippo_afe_reapply_tavil_config(&cfg,newer)==-ESTALE && !calls);
 reset_at=3;
 assert(zippo_afe_reapply_tavil_config(&cfg,ticket)==-ENETRESET && calls==3);
 assert(!zippo_afe_tavil_is_configured());
 calls=0; reset_at=0;
 assert(zippo_afe_reapply_tavil_config(&cfg,ticket)==-ESTALE && !calls);
 assert(!zippo_afe_capture_recovery_epoch(&newer));
 assert(!zippo_afe_reapply_tavil_config(&cfg,newer));
 zippo_afe_set_live(false);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
 assert(!zippo_afe_config_lock && !zippo_afe_submit_lock && !zippo_afe_resets);
 puts("AFE readiness, ordered batch, 12 injected failure/reset/clear cases, recovery epochs and CORE reply matching passed");
}
"""


def main():
    afe = (ROOT / "techpack/audio/dsp/q6afe.c").read_text()
    core = (ROOT / "techpack/audio/dsp/q6core.c").read_text()
    header = (ROOT / "techpack/audio/include/dsp/q6afe-v2.h").read_text()
    source = (
        PRE
        + section(header, "struct zippo_afe_tavil_config {", "int zippo_afe_apply_tavil_config")
        + section(afe, "static unsigned long afe_configured_cmd;", "static struct afe_ctl this_afe;")
        + section(core, "static bool zippo_q6core_initialized;", "#endif")
        + MOCK
        + section(afe, "int afe_set_config(enum afe_config_type", "int afe_send_spdif_clk_cfg(")
        + TESTS
    )
    with tempfile.TemporaryDirectory() as work:
        path = pathlib.Path(work) / "afe.c"
        exe = pathlib.Path(work) / "afe"
        path.write_text(source)
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
