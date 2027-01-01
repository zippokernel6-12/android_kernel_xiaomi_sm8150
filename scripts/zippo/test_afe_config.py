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
#include <stdlib.h>
#include <stddef.h>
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
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
struct atomic_notifier_head { struct notifier_block *nb; };
#define ATOMIC_NOTIFIER_HEAD(name) struct atomic_notifier_head name
static int atomic_notifier_chain_register(struct atomic_notifier_head *head, struct notifier_block *nb) {
 assert(!head->nb); head->nb=nb; return 0;
}
static int atomic_notifier_chain_unregister(struct atomic_notifier_head *head, struct notifier_block *nb) {
 assert(head->nb==nb); head->nb=NULL; return 0;
}
static int atomic_notifier_call_chain(struct atomic_notifier_head *head, unsigned long event, void *data) {
 return head->nb ? head->nb->notifier_call(head->nb,event,data) : 0;
}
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
APR_MOCK = r"""
/* Exercise the real APR event and asynchronous retirement integration. */
#define APR_DEST_QDSP6 0
#define APR_DEST_MODEM 1
#define APR_DEST_MAX 2
#define APR_DL_SMD 0
#define APR_CLIENT_AUDIO 0
#define APR_SUBSYS_DOWN 0
#define APR_SUBSYS_LOADED 2
#define SND_EVENT_DOWN 0
#define SND_EVENT_UP 1
#define GFP_ATOMIC 0
#define pr_info(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define dev_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define place_marker(...) ((void)0)
#define spin_lock(p) mutex_lock(p)
#define spin_unlock(p) mutex_unlock(p)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct work_struct { void (*fn)(struct work_struct *); };
#define INIT_WORK(w, f) ((w)->fn = (f))
struct apr_svc { unsigned dest_id; int err; };
struct apr_priv_mock {
 void *dev; int apr_lock; bool is_initial_boot;
 struct work_struct add_chld_dev_work;
};
static struct apr_priv_mock ap;
static struct apr_priv_mock *apr_priv=&ap;
static struct work_struct apr_cb_work;
static int apr_state;
static void *apr_reset_workqueue=&ap;
static struct work_struct *queued[8];
static unsigned nqueued;
static bool alloc_fail;
static void *kzalloc(size_t n, int flags) {
 (void)flags; return alloc_fail ? NULL : calloc(1,n);
}
#define kfree(p) free(p)
static void queue_work(void *wq, struct work_struct *w) {
 assert(wq && nqueued<8); queued[nqueued++]=w;
}
static void drain_one(void) {
 assert(nqueued);
 struct work_struct *w=queued[0];
 for (unsigned i=1;i<nqueued;i++) queued[i-1]=queued[i];
 nqueued--; w->fn(w);
}
static int apr_deregister(void *h) {
 return ((struct apr_svc *)h)->err;
}
static void apr_set_q6_state(int state) { apr_state=state; }
static void snd_event_notify(void *dev, int state) {
 (void)dev;
 assert(zippo_afe_apr_online == (state==SND_EVENT_UP));
}
static void schedule_work(struct work_struct *w) { (void)w; }
static void cancel_work_sync(struct work_struct *w) { (void)w; }
static struct apr_svc afe_svc={APR_DEST_QDSP6,0}, core_svc={APR_DEST_QDSP6,0},
 modem_svc={APR_DEST_MODEM,0};
static void apr_reset(void *handle);
static void dispatch_event(unsigned long code, uint16_t proc) {
 (void)code;
 assert(proc==APR_DEST_QDSP6 && apr_state==APR_SUBSYS_DOWN);
 assert(!zippo_afe_available_locked() && !zippo_afe_tavil_valid);
 zippo_afe_reset_begin(); apr_reset(&afe_svc); zippo_afe_reset_end();
 assert(!zippo_afe_available_locked()); /* between callbacks */
 zippo_afe_reset_begin(); apr_reset(&core_svc); zippo_afe_reset_end();
}
struct device { struct device *parent; void *of_node, *drvdata; };
struct rpmsg_device { struct device dev; struct { const char *name; } id; };
struct apr_svc_ch_dev { void *handle; int channel_state, wait; };
static struct apr_svc_ch_dev apr_svc_ch[1][2][1];
#define APR_CH_CONNECTED 1
#define APR_CH_DISCONNECTED 0
static const char *edge="lpass";
static int of_property_read_string(void *np,const char *name,const char **out) {
 (void)np;
 if (strcmp(name,"label")) return -EINVAL;
 *out=edge; return 0;
}
static void dev_set_drvdata(struct device *d, void *p) { d->drvdata=p; }
static void *dev_get_drvdata(struct device *d) { return d->drvdata; }
static void wake_up(int *w) { (void)w; }
"""
NOTIFIER_MOCK = r"""
#define SUBSYS_BEFORE_SHUTDOWN 2
#define SUBSYS_AFTER_SHUTDOWN 3
#define SUBSYS_AFTER_POWERUP 1
#define AUDIO_NOTIFIER_SSR_SERVICE 0
#define AUDIO_NOTIFIER_ADSP_DOMAIN 0
static int audio_notifier_service_cb(unsigned long opcode,int service,int domain) {
 assert(service==AUDIO_NOTIFIER_SSR_SERVICE && domain==AUDIO_NOTIFIER_ADSP_DOMAIN);
 if (opcode==SUBSYS_AFTER_SHUTDOWN) apr_adsp_down(opcode);
 if (opcode==SUBSYS_AFTER_POWERUP) apr_adsp_up();
 if (opcode==SUBSYS_BEFORE_SHUTDOWN) assert(!zippo_afe_apr_online && !zippo_afe_tavil_valid);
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
static unsigned ready_events;
static int ready_cb(struct notifier_block *nb, unsigned long event, void *data) {
 assert(!zippo_afe_config_lock && zippo_afe_available_locked() && !zippo_afe_tavil_valid);
 assert(!event && !data);
 ready_events++; return 0;
}
int main(void)
{
 struct notifier_block ready_nb={.notifier_call=ready_cb};
 assert(!zippo_afe_register_recovery_notifier(&ready_nb));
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
 /* Both real ADSP-UP and RPMSG probe are required. */
 assert(zippo_afe_apply_tavil_config(&cfg)==-ENETRESET && !calls);
 struct device parent={0};
 struct rpmsg_device rp={.dev={.parent=&parent},.id={"apr_audio_svc"}};
 struct rpmsg_device modem={.dev={.parent=&parent},.id={"apr_audio_svc"}};
 apr_adsp_up();
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 edge="modem"; assert(!apr_tal_rpmsg_probe(&modem));
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 assert(!ready_events);
 edge="lpass"; assert(!apr_tal_rpmsg_probe(&rp));
 assert(ready_events==1);
 assert(!zippo_afe_capture_recovery_epoch(&ticket));
 apr_tal_rpmsg_remove(&modem); /* modem does not change ADSP gate */
 assert(!zippo_afe_capture_recovery_epoch(&newer) && ticket==newer);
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
 /* Real DOWN dispatch invalidates before service callbacks. UP alone
  * cannot reopen while asynchronous old APR deregistrations remain. */
 calls=0;
 struct notifier_block nb={0};
 unsigned before_ready=ready_events;
 audio_notifier_ssr_adsp_cb(&nb,SUBSYS_BEFORE_SHUTDOWN,NULL);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET && nqueued==0);
 audio_notifier_ssr_adsp_cb(&nb,SUBSYS_AFTER_SHUTDOWN,NULL);
 assert(nqueued==2 && zippo_afe_apr_pending==2);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 apr_tal_rpmsg_remove(&rp);
 audio_notifier_ssr_adsp_cb(&nb,SUBSYS_AFTER_POWERUP,NULL);
 assert(!apr_tal_rpmsg_probe(&rp));
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 drain_one();
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET && ready_events==before_ready);
 drain_one();
 assert(ready_events==before_ready+1);
 assert(!zippo_afe_apr_pending && !zippo_afe_capture_recovery_epoch(&ticket));
 assert(!zippo_afe_reapply_tavil_config(&cfg,ticket) && calls==4);
 /* Channel-only loss stays fenced after re-probe until ADSP UP. */
 apr_tal_rpmsg_remove(&rp);
 assert(!zippo_afe_tavil_is_configured());
 assert(!apr_tal_rpmsg_probe(&rp));
 assert(zippo_afe_capture_recovery_epoch(&newer)==-ENETRESET);
 apr_adsp_up();
 assert(!zippo_afe_capture_recovery_epoch(&newer) && ticket!=newer);
 calls=0;
 assert(zippo_afe_reapply_tavil_config(&cfg,ticket)==-ESTALE && !calls);
 apr_reset(&modem_svc); assert(!zippo_afe_apr_pending);
 drain_one(); assert(!zippo_afe_apr_failed);
 /* No queue/alloc or deregistration failure may be silently ignored. */
 apr_reset_workqueue=NULL;
 apr_reset(&afe_svc);
 assert(!zippo_afe_apr_pending && zippo_afe_apr_failed);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 apr_reset_workqueue=&ap;
 /* Isolate the other injected failures with a fresh mock latch. */
 zippo_afe_apr_failed=false;
 alloc_fail=true; apr_reset(&afe_svc); alloc_fail=false;
 assert(!zippo_afe_apr_pending && zippo_afe_apr_failed);
 zippo_afe_apr_failed=false; core_svc.err=-EIO;
 apr_reset(&core_svc); assert(zippo_afe_apr_pending==1);
 drain_one();
 assert(!zippo_afe_apr_pending && zippo_afe_apr_failed);
 apr_adsp_up();
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 before_ready=ready_events;
 assert(!zippo_afe_unregister_recovery_notifier(&ready_nb));
 zippo_afe_apr_failed=false;
 apr_adsp_up();
 assert(ready_events==before_ready);
 zippo_afe_set_live(false);
 assert(zippo_afe_capture_recovery_epoch(&ticket)==-ENETRESET);
 assert(!zippo_afe_tavil_is_configured() && !afe_configured_cmd);
 assert(!zippo_afe_config_lock && !zippo_afe_submit_lock && !zippo_afe_resets);
 puts("AFE readiness, ordered batch, 12 injected failure/reset/clear cases, recovery epochs, CORE reply matching and APR event/retirement fencing passed");
}
"""


def main():
    afe = (ROOT / "techpack/audio/dsp/q6afe.c").read_text()
    core = (ROOT / "techpack/audio/dsp/q6core.c").read_text()
    header = (ROOT / "techpack/audio/include/dsp/q6afe-v2.h").read_text()
    apr = (ROOT / "techpack/audio/ipc/apr.c").read_text()
    tal = (ROOT / "techpack/audio/ipc/apr_tal_rpmsg.c").read_text()
    notifier = (ROOT / "techpack/audio/dsp/audio_notifier.c").read_text()
    source = (
        PRE
        + section(header, "struct zippo_afe_tavil_config {", "int zippo_afe_apply_tavil_config")
        + section(afe, "static unsigned long afe_configured_cmd;", "static struct afe_ctl this_afe;")
        + section(core, "static bool zippo_q6core_initialized;", "#endif")
        + MOCK
        + section(afe, "int afe_set_config(enum afe_config_type", "int afe_send_spdif_clk_cfg(")
        + APR_MOCK
        + section(apr, "struct apr_reset_work {", "struct apr_chld_device {")
        + section(apr, "static void apr_reset_deregister(struct work_struct *work)\n{", "static void state_notify_cb")
        + section(apr, "void apr_reset(void *handle)", "/* Dispatch the Reset events")
        + section(apr, "static void apr_adsp_down(", "static void apr_add_child_devices(")
        + section(apr, "static void apr_adsp_up(", "int apr_load_adsp_image(")
        + section(tal, "static int apr_tal_rpmsg_probe(", "static const struct rpmsg_device_id")
        + NOTIFIER_MOCK
        + section(notifier, "static int audio_notifier_ssr_adsp_cb(struct notifier_block *this,\n"
                  "\t\t\t\t     unsigned long opcode, void *data)\n{",
                  "static int audio_notifier_ssr_modem_cb")
        + TESTS
    )
    with tempfile.TemporaryDirectory() as work:
        path = pathlib.Path(work) / "afe.c"
        exe = pathlib.Path(work) / "afe"
        path.write_text(source)
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
