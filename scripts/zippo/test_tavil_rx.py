#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise inactive Tavil RX, DAPM graph and clock votes with mocked APIs."""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CODEC = ROOT / "techpack/audio/asoc/codecs/wcd934x/wcd934x.c"
SLIM = ROOT / "techpack/audio/asoc/zippo-tavil-slim0.c"
LINKS = ROOT / "techpack/audio/asoc/zippo-tavil-links.c"

def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]

PRE = r"""#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stddef.h>
#define CONFIG_ZIPPO_AUDIO_TAVIL 1
#define CONFIG_ZIPPO_AUDIO_MACHINE_LINKS 1
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1UL << (n))
#define IS_ERR_OR_NULL(p) (!(p))
#define WCD934X_MCLK_CLK_9P6MHZ 9600000
#define POWER_RESUME 1
#define POWER_COLLAPSE 0
#define WCD_CLK_MCLK 1
#define SIDO_SOURCE_RCO_BG 2
#define CLK_MODE 0
#define CLK_INTERNAL 1
#define SND_SOC_DAPM_PRE_PMU 1
#define SND_SOC_DAPM_POST_PMD 2
#define SND_SOC_NOPM -1
typedef uint32_t u32;
typedef uint64_t u64;
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v, x) ((v) = (x))
static bool test_bit(unsigned n, unsigned long *p) { return (*p & BIT(n)) != 0; }
#define WCD934X_RX_MAX 8
#define WCD934X_RX_PORT_START_NUMBER 16
#define WCD934X_TX_MAX 16
#define WCD934X_TX13 13
#define AIF1_PB 1
#define AIF4_MAD_TX 2
#define WCD9XXX_INTERFACE_TYPE_SLIMBUS 3
#define MSM_BACKEND_DAI_SLIMBUS_0_RX 10
#define MSM_BACKEND_DAI_SLIMBUS_0_TX 11
#define SLIMBUS_0_RX 16384
#define SLIMBUS_0_TX 16385
#define SNDRV_PCM_STREAM_PLAYBACK 0
#define SNDRV_PCM_STREAM_CAPTURE 1
typedef uint8_t u8;
#define mutex_lock(p) do { assert(!*(p)); *(p) = 1; } while (0)
#define mutex_unlock(p) do { assert(*(p)); *(p) = 0; } while (0)
#define dev_err(...) ((void)0)
#define dev_dbg(...) ((void)0)
struct list_head { bool linked; };
static bool list_empty(struct list_head *p) { return !p->linked; }
static void list_add_tail(struct list_head *p, struct list_head *head) {
    assert(!p->linked); p->linked = head->linked = true;
}
struct device_node {
    bool compatible, available;
    u32 rate;
    int count, rate_cells;
    const char *routes[18];
};
struct device { struct device *parent; void *drvdata; struct device_node *of_node; };
struct snd_soc_component;
struct snd_soc_card;
struct snd_soc_pcm_runtime;
struct snd_soc_dapm_context {
    struct snd_soc_component *component;
    struct snd_soc_card *card;
};
struct snd_kcontrol { int unused; };
struct snd_soc_dapm_widget {
    const char *name;
    struct snd_soc_dapm_context *dapm;
    bool is_supply;
    int (*event)(struct snd_soc_dapm_widget *, struct snd_kcontrol *, int);
    int event_flags;
};
struct snd_soc_dapm_route { const char *sink, *control, *source; };
struct snd_soc_card {
    struct device *dev;
    bool instantiated;
    int pcm_mutex, dapm_mutex;
    struct snd_card *snd_card;
    struct snd_soc_dai_link *dai_link;
    int num_links;
    struct snd_soc_pcm_runtime *runtimes[4];
    unsigned nruntimes;
    struct snd_soc_dapm_widget widgets[32];
    unsigned nwidgets;
};
#define SND_SOC_DAPM_SUPPLY(n,r,s,i,e,f) { .name=n,.is_supply=true,.event=e,.event_flags=f }
#define SND_SOC_DAPM_MIC(n,e) { .name=n,.event=e }
#define snd_soc_card_is_instantiated(card) ((card) && (card)->instantiated)
#define snd_soc_dpcm_mutex_lock(card) mutex_lock(&(card)->pcm_mutex)
#define snd_soc_dpcm_mutex_unlock(card) mutex_unlock(&(card)->pcm_mutex)
#define snd_soc_dpcm_mutex_assert_held(card) assert((card)->pcm_mutex)
#define snd_soc_dapm_mutex_lock(card) do { assert((card)->pcm_mutex); mutex_lock(&(card)->dapm_mutex); } while (0)
#define snd_soc_dapm_mutex_unlock(card) mutex_unlock(&(card)->dapm_mutex)
#define for_each_card_rtds(card, rtd) \
    for (unsigned _ri=0; _ri<(card)->nruntimes && ((rtd)=(card)->runtimes[_ri]); _ri++)
#define for_each_card_widgets(card, w) \
    for (unsigned _wi=0; _wi<(card)->nwidgets && ((w)=&(card)->widgets[_wi]); _wi++)
struct snd_soc_component_driver { int unused; };
static const struct snd_soc_component_driver soc_codec_dev_tavil, foreign_driver;
struct snd_soc_component {
    struct device *dev;
    const struct snd_soc_component_driver *driver;
    void *drvdata;
    const char *name_prefix;
    unsigned active;
    struct snd_soc_dapm_context dapm;
};
#define snd_soc_component_active(c) ((c)->active)
#define snd_soc_component_get_dapm(c) (&(c)->dapm)
struct snd_soc_dai_driver { const char *name; };
struct snd_soc_dai {
    unsigned id;
    struct snd_soc_dai_driver *driver;
    struct snd_soc_component *component;
    unsigned active;
};
#define snd_soc_dai_active(dai) ((dai)->active)
struct snd_soc_dai_link {
    unsigned num_cpus, num_codecs, id;
    int (*init)(struct snd_soc_pcm_runtime *);
};
struct snd_soc_dai_link_component { int unused; };
struct snd_card { int power; };
#define SNDRV_CTL_POWER_D0 0
#define snd_power_get_state(card) ((card)->power)
struct snd_soc_pcm_runtime {
    struct snd_soc_dai_link *dai_link;
    struct snd_soc_dai **dais;
    struct snd_soc_card *card;
    bool pop_wait;
};
#define for_each_rtd_dais(rtd, i, dai) \
    for ((i)=0; (i)<(int)((rtd)->dai_link->num_cpus+(rtd)->dai_link->num_codecs) && \
        ((dai)=(rtd)->dais[i]); (i)++)
#define snd_soc_rtd_to_cpu(rtd, i) ((rtd)->dais[i])
#define snd_soc_rtd_to_codec(rtd, i) ((rtd)->dais[(rtd)->dai_link->num_cpus + (i)])
#define snd_soc_component_get_drvdata(c) ((c)->drvdata)
#define dev_get_drvdata(d) ((d)->drvdata)
struct slim_device { u8 e_addr[6], laddr; };
struct wcd9xxx_ch { struct list_head list; unsigned port, ch_num, ch_h; u32 sph; };
struct wcd9xxx {
    struct slim_device *slim, *slim_slave;
    bool dev_up;
    struct wcd9xxx_ch *tx_chs, *rx_chs;
    unsigned num_tx_port, num_rx_port;
    unsigned long slim_rx_claims, slim_tx_claims;
    u32 mclk_rate;
};
struct afe_param_cdc_slimbus_slave_cfg {
    uint32_t minor_version, device_enum_addr_lsw, device_enum_addr_msw;
    uint16_t tx_slave_port_offset, rx_slave_port_offset;
} __attribute__((packed));
enum afe_config_type {
    AFE_SLIMBUS_SLAVE_CONFIG, AFE_CDC_REGISTERS_CONFIG,
    AFE_CDC_REGISTER_PAGE_CONFIG, AFE_AANC_VERSION
};
struct zippo_afe_tavil_config {
    void *registers, *page;
    struct afe_param_cdc_slimbus_slave_cfg *slave;
    void *aanc;
};
struct mock_resmgr { int lock; };
struct mock_clk { int unused; };
#define WCD9XXX_V2_BG_CLK_LOCK(r) mutex_lock(&(r)->lock)
#define WCD9XXX_V2_BG_CLK_UNLOCK(r) mutex_unlock(&(r)->lock)
struct tavil_priv {
    struct device *dev;
    struct wcd9xxx *wcd9xxx;
    struct snd_soc_component *component;
    int codec_mutex, zippo_rx_lock, intf_type;
    struct snd_soc_pcm_runtime *zippo_rx_owner;
    bool zippo_rx_ready, zippo_rx_afe_owned, zippo_bus_lost;
    u8 zippo_rx_pgd_la, zippo_rx_ifd_la;
    bool zippo_dapm_attempted, zippo_dapm_ready;
    unsigned long zippo_mclk_votes[2], status_mask;
    struct mock_resmgr *resmgr;
    struct mock_clk *wcd_ext_clk;
    struct { struct list_head wcd9xxx_ch_list; } dai[3];
    struct afe_param_cdc_slimbus_slave_cfg slimbus_slave_cfg;
};
static struct tavil_priv tavil;
static struct slim_device slim = { {0, 1, 0x50, 2, 0x17, 2}, 7 };
static struct wcd9xxx_ch tx_chs[16], rx_chs[8];
static struct slim_device ifd = { {0, 0, 0x50, 2, 0x17, 2}, 8 };
static struct wcd9xxx core = { .slim=&slim, .slim_slave=&ifd, .dev_up=true,
    .tx_chs=tx_chs, .rx_chs=rx_chs, .num_tx_port=16, .num_rx_port=8, .mclk_rate=9600000 };
static struct device_node node = {
    true, true, 9600000, 18, 1, {
        "AIF4 VI", "MCLK", "RX_BIAS", "MCLK", "MADINPUT", "MCLK",
        "AMIC2", "MIC BIAS2", "MIC BIAS2", "Headset Mic",
        "AMIC4", "MIC BIAS4", "MIC BIAS4", "ANCLeft Headset Mic",
        "AMIC1", "MIC BIAS1", "MIC BIAS1", "Handset Mic"
    }
};
static struct device parent = { .drvdata=&core }, dev = { .parent=&parent };
static struct device carddev = { .of_node=&node };
static struct snd_soc_card card = { .dev=&carddev };
static struct snd_soc_component comp = {
    .dev=&dev, .driver=&soc_codec_dev_tavil, .drvdata=&tavil,
    .dapm={ &comp, &card }
};
static struct mock_resmgr resmgr;
static struct mock_clk clk;
static int power_users, svs_users, ext_users, bias_users, block_users, sido_calls;
static int get_fail, put_fail, widget_err, route_err, route_calls;
static bool machine_ok = true;
static struct snd_soc_dai_driver cpu_drv = {"q6"}, codec_drv = {"tavil_rx1"};
static struct snd_soc_dai cpu = {SLIMBUS_0_RX, &cpu_drv, NULL, 0};
static struct snd_soc_dai codec = {AIF1_PB, &codec_drv, &comp, 0};
static struct snd_soc_dai *dais[] = {&cpu, &codec};
static struct snd_soc_dai_link link = {1, 1, MSM_BACKEND_DAI_SLIMBUS_0_RX, NULL};
static struct snd_soc_pcm_runtime rtd = {&link, dais, &card, false},
    other = {&link, dais, &card, false};
static struct snd_soc_dai fe_dai = {0, &cpu_drv, NULL, 0};
static struct snd_soc_dai *fe_dais[] = {&fe_dai};
static struct snd_soc_dai_link fe_link = {1, 0, 0, NULL};
static struct snd_soc_pcm_runtime fe = {&fe_link, fe_dais, &card, false};
struct snd_pcm_substream { struct snd_soc_pcm_runtime *rtd; int stream; };
struct snd_pcm_hw_params { unsigned rate, channels, format; };
#define snd_soc_substream_to_rtd(s) ((s)->rtd)
#define SNDRV_PCM_FORMAT_S16_LE 2
#define SNDRV_PCM_TRIGGER_START 1
#define SNDRV_PCM_TRIGGER_RESUME 2
#define SNDRV_PCM_TRIGGER_PAUSE_RELEASE 3
#define SNDRV_PCM_TRIGGER_STOP 4
#define SNDRV_PCM_TRIGGER_SUSPEND 5
#define SNDRV_PCM_TRIGGER_PAUSE_PUSH 6
#define params_rate(p) ((p)->rate)
#define params_channels(p) ((p)->channels)
#define params_format(p) ((p)->format)
struct snd_soc_ops {
    int (*startup)(struct snd_pcm_substream *);
    void (*shutdown)(struct snd_pcm_substream *);
    int (*hw_params)(struct snd_pcm_substream *, struct snd_pcm_hw_params *);
    int (*prepare)(struct snd_pcm_substream *);
    int (*trigger)(struct snd_pcm_substream *, int);
};
static unsigned get_map_calls, set_map_calls;
static int snd_soc_dai_get_channel_map(struct snd_soc_dai *d, unsigned *tn,
        unsigned *tx, unsigned *rn, unsigned *rx)
{
    assert(d == &codec);
    get_map_calls++;
    *tn=0; *rn=1; rx[0]=144;
    return 0;
}
static int snd_soc_dai_set_channel_map(struct snd_soc_dai *d, unsigned tn,
        unsigned *tx, unsigned rn, unsigned *rx)
{
    assert(d == &cpu && tn==0 && rn==1 && rx[0]==144);
    set_map_calls++;
    return 0;
}
static int claim_calls, release_calls, apply_calls, clear_calls;
static int claim_err, release_err, apply_err, missing_payload = -1;
static bool leave_claims, invalidate, configured;
static int registers, page, aanc;
static int ready_err, idle_err;
static u64 recovery_epoch = 10;
enum slim_flow { SLIM_SRC, SLIM_SINK };
static int slim_get_slaveport(u8 la, unsigned port, u32 *sph, enum slim_flow flow) {
    *sph = ((u32)la << 16) | ((u32)flow << 8) | port;
    return 0;
}
static int zippo_slim_check_ready(struct slim_device *sb) {
    assert(tavil.zippo_rx_lock && tavil.codec_mutex && (sb == &slim || sb == &ifd));
    return ready_err;
}
static int zippo_slim_check_idle_claims(struct slim_device *sb, unsigned first, unsigned count) {
    assert(tavil.zippo_rx_lock && tavil.codec_mutex && sb == &slim && first == 128 && count == 24);
    return idle_err;
}

static int wcd9xxx_init_slimslave(struct wcd9xxx *c, u8 la,
    unsigned tn, const unsigned *tx, unsigned rn, const unsigned *rx)
{
    assert(tavil.codec_mutex && tavil.zippo_rx_lock);
    assert(c == &core && la == 7 && tn == 16 && rn == 8);
    assert(!c->slim_rx_claims && !c->slim_tx_claims);
    for (unsigned i = 0; i < tn; i++) assert(tx[i] == 128 + i);
    for (unsigned i = 0; i < rn; i++) assert(rx[i] == 144 + i);
    claim_calls++;
    if (claim_err) {
        if (leave_claims) c->slim_rx_claims = 1;
        return claim_err;
    }
    c->slim_rx_claims = 0xff; c->slim_tx_claims = 0xffff;
    for (unsigned i=0; i<tn; i++) {
        c->tx_chs[i].port=i; c->tx_chs[i].ch_num=c->tx_chs[i].ch_h=tx[i];
        slim_get_slaveport(la,i,&c->tx_chs[i].sph,SLIM_SRC);
    }
    for (unsigned i=0; i<rn; i++) {
        c->rx_chs[i].port=16+i; c->rx_chs[i].ch_num=c->rx_chs[i].ch_h=rx[i];
        slim_get_slaveport(la,16+i,&c->rx_chs[i].sph,SLIM_SINK);
    }
    return 0;
}
static int wcd9xxx_deinit_slimslave(struct wcd9xxx *c)
{
    assert(tavil.codec_mutex && tavil.zippo_rx_lock && c == &core);
    assert(!configured && !power_users && !svs_users &&
           !ext_users && !bias_users && !block_users);
    release_calls++;
    if (release_err) return release_err;
    c->slim_tx_claims = c->slim_rx_claims = 0;
    c->tx_chs[13].list.linked = false;
    tavil.dai[AIF4_MAD_TX].wcd9xxx_ch_list.linked = false;
    return 0;
}
static void *tavil_get_afe_config(struct snd_soc_component *c, enum afe_config_type type)
{
    assert(c == &comp && tavil.codec_mutex);
    if ((int)type == missing_payload) return NULL;
    switch (type) {
    case AFE_SLIMBUS_SLAVE_CONFIG: return &tavil.slimbus_slave_cfg;
    case AFE_CDC_REGISTERS_CONFIG: return &registers;
    case AFE_CDC_REGISTER_PAGE_CONFIG: return &page;
    case AFE_AANC_VERSION: return &aanc;
    }
    assert(0);
    return NULL;
}
static int zippo_afe_apply_tavil_config(const struct zippo_afe_tavil_config *cfg)
{
    assert(!tavil.codec_mutex && tavil.zippo_rx_lock);
    assert(core.slim_tx_claims == 0xffff && core.slim_rx_claims == 0xff);
    assert(core.tx_chs[13].list.linked);
    assert(cfg->registers == &registers && cfg->page == &page && cfg->aanc == &aanc);
    assert(cfg->slave != &tavil.slimbus_slave_cfg);
    assert(!memcmp(cfg->slave, &tavil.slimbus_slave_cfg, sizeof(*cfg->slave)));
    apply_calls++;
    configured = !apply_err && !invalidate;
    return apply_err;
}
static int zippo_afe_reapply_tavil_config(const struct zippo_afe_tavil_config *cfg, u64 epoch) {
    assert(card.pcm_mutex && card.dapm_mutex);
    if (epoch != recovery_epoch) return -ESTALE;
    if (configured) return -EALREADY;
    int ret = zippo_afe_apply_tavil_config(cfg);
    if (invalidate) recovery_epoch++;
    return ret;
}
static bool zippo_afe_tavil_configured_in_epoch(u64 epoch) {
    return configured && epoch == recovery_epoch;
}
static bool zippo_afe_tavil_is_configured(void) { return configured; }
static int capture_err;
static int zippo_afe_capture_recovery_epoch(u64 *epoch) {
    if (capture_err) return capture_err;
    if (configured) return -EALREADY;
    *epoch=recovery_epoch;
    return 0;
}
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
typedef int spinlock_t;
#define spin_lock_init(p) (*(p)=0)
#define spin_lock_irqsave(p,f) do { (f)=0; mutex_lock(p); } while (0)
#define spin_unlock_irqrestore(p,f) do { (void)(f); mutex_unlock(p); } while (0)
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
#define NOTIFY_OK 1
static struct notifier_block *listener;
static int register_err, register_calls, unregister_calls, cancel_calls;
static int zippo_afe_register_recovery_notifier(struct notifier_block *nb) {
    assert(!listener);
    if (register_err) return register_err;
    listener=nb; register_calls++;
    return 0;
}
static int zippo_afe_unregister_recovery_notifier(struct notifier_block *nb) {
    assert(listener==nb);
    listener=NULL; unregister_calls++;
    return 0;
}
struct work_struct { void (*fn)(struct work_struct *); };
struct delayed_work { struct work_struct work; bool pending; };
#define to_delayed_work(w) container_of(w,struct delayed_work,work)
#define INIT_DELAYED_WORK(w,f) do { (w)->work.fn=(f); (w)->pending=false; } while (0)
#define msecs_to_jiffies(ms) (ms)
static int mock_wq, *system_freezable_wq=&mock_wq;
static bool mod_delayed_work(int *q,struct delayed_work *w,unsigned delay) {
    assert(q==system_freezable_wq && delay);
    bool pending=w->pending; w->pending=true; return pending;
}
static bool queue_delayed_work(int *q,struct delayed_work *w,unsigned delay) {
    assert(q==system_freezable_wq && delay);
    if (w->pending) return false;
    w->pending=true; return true;
}
static void cancel_delayed_work_sync(struct delayed_work *w) {
    assert(!listener); w->pending=false; cancel_calls++;
}
static void run_delayed(struct delayed_work *w) {
    assert(w->pending); w->pending=false; w->work.fn(&w->work);
}
static void zippo_afe_clear_tavil_config(void) {
    assert(!tavil.codec_mutex && (tavil.zippo_rx_lock || tavil.zippo_bus_lost));
    clear_calls++; configured = false; recovery_epoch++;
}

/* Mocks assert lock order, stage order and balanced shared references. */
static void clock_lock(void) {
    assert(tavil.zippo_rx_lock && resmgr.lock && !tavil.codec_mutex);
}
static int tavil_dig_core_power_collapse(struct tavil_priv *p, int mode) {
    assert(p == &tavil); clock_lock();
    if (mode == POWER_RESUME) {
        if (get_fail == 1) return -EIO;
        power_users++;
    } else {
        if (put_fail == 5) return -EBUSY;
        assert(power_users > svs_users); power_users--;
    }
    return 0;
}
static void tavil_vote_svs(struct tavil_priv *p, bool enable) {
    assert(p == &tavil); clock_lock();
    if (enable) { assert(power_users > svs_users); svs_users++; }
    else { assert(svs_users > ext_users); svs_users--; }
}
static int clk_prepare_enable(struct mock_clk *p) {
    assert(p == &clk); clock_lock();
    assert(svs_users > ext_users);
    if (get_fail == 2) return -EIO;
    ext_users++; return 0;
}
static void clk_disable_unprepare(struct mock_clk *p) {
    assert(p == &clk); clock_lock();
    assert(ext_users > bias_users); ext_users--;
}
static int wcd_resmgr_enable_master_bias(struct mock_resmgr *p) {
    assert(p == &resmgr); clock_lock();
    assert(ext_users > bias_users);
    if (get_fail == 3) return -EIO;
    bias_users++; return 0;
}
static int wcd_resmgr_disable_master_bias(struct mock_resmgr *p) {
    assert(p == &resmgr); clock_lock();
    assert(bias_users > block_users);
    if (put_fail == 2) return -EBUSY;
    bias_users--; return 0;
}
static int wcd_resmgr_enable_clk_block(struct mock_resmgr *p, int type) {
    assert(p == &resmgr && type == WCD_CLK_MCLK); clock_lock();
    assert(bias_users > block_users);
    if (get_fail == 4) return -EIO;
    block_users++; return 0;
}
static int wcd_resmgr_disable_clk_block(struct mock_resmgr *p, int type) {
    assert(p == &resmgr && type == WCD_CLK_MCLK); clock_lock();
    assert(block_users > 0);
    if (put_fail == 1) return -EBUSY;
    block_users--; return 0;
}
static void wcd_resmgr_set_sido_input_src(struct mock_resmgr *p, int type) {
    assert(p == &resmgr && type == SIDO_SOURCE_RCO_BG); clock_lock();
    assert(block_users > 0); sido_calls++;
}
static bool of_machine_is_compatible(const char *s) {
    assert(!strcmp(s, "lenovo,zippo")); return machine_ok;
}
static bool of_device_is_compatible(struct device_node *np, const char *s) {
    assert(!strcmp(s, "qcom,sm8150-asoc-snd-tavil")); return np->compatible;
}
static bool of_device_is_available(struct device_node *np) { return np->available; }
static int of_property_count_u32_elems(struct device_node *np, const char *s) {
    assert(!strcmp(s, "qcom,tavil-mclk-clk-freq")); return np->rate_cells;
}
static int of_property_read_u32(struct device_node *np, const char *s, u32 *rate) {
    assert(!strcmp(s, "qcom,tavil-mclk-clk-freq")); *rate=np->rate; return 0;
}
static int of_property_count_strings(struct device_node *np, const char *s) {
    assert(!strcmp(s, "qcom,audio-routing")); return np->count;
}
static int of_property_read_string_index(struct device_node *np, const char *s,
                                         unsigned i, const char **name) {
    assert(!strcmp(s, "qcom,audio-routing"));
    if (i >= (unsigned)np->count || !np->routes[i]) return -EINVAL;
    *name=np->routes[i]; return 0;
}
static struct snd_soc_dapm_widget *find_widget(const char *name) {
    for (unsigned i=0; i<card.nwidgets; i++)
        if (!strcmp(card.widgets[i].name, name)) return &card.widgets[i];
    return NULL;
}
static int snd_soc_dapm_new_controls(struct snd_soc_dapm_context *dapm,
                                    const struct snd_soc_dapm_widget *w, unsigned n) {
    assert(dapm == &comp.dapm && !tavil.zippo_rx_lock && n == 5);
    for (unsigned i=0; i<n; i++) {
        assert(!find_widget(w[i].name));
        card.widgets[card.nwidgets] = w[i];
        card.widgets[card.nwidgets++].dapm = dapm;
        if (widget_err) return widget_err;
    }
    return 0;
}
static int snd_soc_dapm_add_routes(struct snd_soc_dapm_context *dapm,
                                  const struct snd_soc_dapm_route *r, int n) {
    assert(dapm == &comp.dapm && !tavil.zippo_rx_lock && n == 13);
    int signal=0, bias=0, clocks=0, txclocks=0;
    for (int i=0; i<n; i++) {
        struct snd_soc_dapm_widget *src=find_widget(r[i].source), *sink=find_widget(r[i].sink);
        assert(src && sink && !r[i].control);
        assert(src->dapm==dapm && sink->dapm==dapm);
        assert(!sink->is_supply || src->is_supply); /* 6.12 rejects legacy mic->supply */
        if (!strncmp(r[i].sink,"AMIC",4)) {
            if (src->is_supply) bias++;
            else {
                const char *wanted = !strcmp(r[i].sink,"AMIC1") ? "Handset Mic" :
                    !strcmp(r[i].sink,"AMIC2") ? "Headset Mic" :
                    !strcmp(r[i].sink,"AMIC4") ? "ANCLeft Headset Mic" : NULL;
                assert(wanted && !strcmp(r[i].source,wanted)); signal++;
            }
        } else if (!strcmp(r[i].source,"MCLK")) clocks++;
        else if (!strcmp(r[i].source,"MCLK TX")) txclocks++;
        else assert(0);
    }
    assert(signal==3 && bias==3 && clocks==3 && txclocks==4);
    route_calls++;
    return route_err;
}
"""

MAIN = r"""
static void empty(void) {
    assert(!core.slim_rx_claims && !core.slim_tx_claims);
    assert(!tavil.zippo_rx_owner && !tavil.zippo_rx_afe_owned && !configured);
    assert(list_empty(&tx_chs[13].list));
    assert(!tavil.codec_mutex && !tavil.zippo_rx_lock && !resmgr.lock);
    assert(!tavil.zippo_mclk_votes[0] && !tavil.zippo_mclk_votes[1]);
    assert(!power_users && !svs_users && !ext_users && !bias_users && !block_users);
}

static void reset_graph(void) {
    static const char *names[] = {
        "AIF4 VI", "RX_BIAS", "MADINPUT", "AMIC1", "AMIC2", "AMIC4",
        "MIC BIAS1", "MIC BIAS2", "MIC BIAS3", "MIC BIAS4"
    };
    assert(!tavil.zippo_rx_owner && !tavil.zippo_mclk_votes[0] && !tavil.zippo_mclk_votes[1]);
    tavil.zippo_dapm_attempted = tavil.zippo_dapm_ready = false;
    card.nwidgets = ARRAY_SIZE(names);
    for (unsigned i=0; i<card.nwidgets; i++)
        card.widgets[i] = (struct snd_soc_dapm_widget) {
            .name=names[i], .dapm=&comp.dapm, .is_supply=(i==1 || i>=6)
        };
}
static void graph_and_clocks(void) {
    tavil.resmgr = &resmgr; tavil.wcd_ext_clk = &clk;
    reset_graph();
    card.nwidgets--;
    assert(zippo_tavil_check_dapm_widgets(&comp.dapm)==-EINVAL);
    card.nwidgets++;
    card.widgets[0].dapm=NULL;
    assert(zippo_tavil_check_dapm_widgets(&comp.dapm)==-EINVAL);
    card.widgets[0].dapm=&comp.dapm;
    card.widgets[card.nwidgets]=card.widgets[0]; card.nwidgets++;
    assert(zippo_tavil_check_dapm_widgets(&comp.dapm)==-EINVAL);
    card.nwidgets--;
    assert(zippo_tavil_prepare_dapm(&rtd) == -EAGAIN);
    assert(zippo_tavil_rx_init(&rtd) == 0);
    assert(zippo_tavil_prepare_dapm(&other) == -EAGAIN);
    node.rate=19200000; assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    node.rate=9600000; node.count=17; assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    node.count=18;
    node.routes[4]="wrong"; assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    node.routes[4]="MADINPUT";
    node.available=false; assert(zippo_tavil_prepare_dapm(&rtd)==-ENODEV);
    node.available=true; card.instantiated=true;
    assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    card.instantiated=false; core.mclk_rate=12288000;
    assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    core.mclk_rate=9600000;
    card.widgets[1].is_supply=false;
    assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    assert(zippo_tavil_prepare_dapm(&rtd)==-EBUSY);
    zippo_tavil_rx_exit(&rtd); empty(); reset_graph();
    assert(zippo_tavil_rx_init(&rtd)==0);
    widget_err=-ENOMEM;
    assert(zippo_tavil_prepare_dapm(&rtd)==-ENOMEM);
    assert(zippo_tavil_prepare_dapm(&rtd)==-EBUSY);
    assert(!tavil.zippo_dapm_ready && !power_users);
    zippo_tavil_rx_exit(&rtd); empty(); reset_graph(); widget_err=0;
    assert(zippo_tavil_rx_init(&rtd)==0);
    route_err=-EINVAL;
    assert(zippo_tavil_prepare_dapm(&rtd)==-EINVAL);
    assert(!tavil.zippo_dapm_ready);
    zippo_tavil_rx_exit(&rtd); empty(); reset_graph(); route_err=0;
    assert(zippo_tavil_rx_init(&rtd)==0);
    assert(zippo_tavil_prepare_dapm(&rtd)==0 && tavil.zippo_dapm_ready);
    assert(zippo_tavil_prepare_dapm(&rtd)==-EBUSY);
    assert(route_calls==2 && !power_users && !sido_calls);
    struct snd_soc_dapm_widget *r=find_widget("MCLK"), *t=find_widget("MCLK TX");
    assert(r && t && r->event && t->event);
    assert(r->event(r,NULL,SND_SOC_DAPM_POST_PMD)==0);
    assert(r->event(r,NULL,99)==-EINVAL);
    assert(zippo_tavil_clock_event(NULL,SND_SOC_DAPM_PRE_PMU,ZIPPO_MCLK_RX)==-EINVAL);
    assert(zippo_tavil_clock_event(r,SND_SOC_DAPM_PRE_PMU,ZIPPO_MCLK_COUNT)==-EINVAL);
    tavil.status_mask=BIT(CLK_MODE);
    assert(t->event(t,NULL,SND_SOC_DAPM_PRE_PMU)==-EOPNOTSUPP);
    tavil.status_mask=0;
    for (get_fail=1; get_fail<=4; get_fail++) {
        assert(r->event(r,NULL,SND_SOC_DAPM_PRE_PMU)==-EIO);
        assert(!power_users && !svs_users && !ext_users && !bias_users && !block_users);
        assert(!tavil.zippo_mclk_votes[0] && !sido_calls);
    }
    get_fail=4; put_fail=2;
    assert(r->event(r,NULL,SND_SOC_DAPM_PRE_PMU)==-EIO);
    assert(power_users==1 && svs_users==1 && ext_users==1 && bias_users==1 && !block_users);
    assert(r->event(r,NULL,SND_SOC_DAPM_PRE_PMU)==-EBUSY);
    put_fail=0; get_fail=0;
    assert(r->event(r,NULL,SND_SOC_DAPM_POST_PMD)==0);
    assert(!power_users && !tavil.zippo_mclk_votes[0]);
    assert(r->event(r,NULL,SND_SOC_DAPM_PRE_PMU)==0);
    assert(r->event(r,NULL,SND_SOC_DAPM_PRE_PMU)==-EBUSY);
    assert(t->event(t,NULL,SND_SOC_DAPM_PRE_PMU)==0);
    assert(power_users==2 && block_users==2 && sido_calls==2);
    tavil.status_mask=BIT(CLK_MODE);
    assert(t->event(t,NULL,SND_SOC_DAPM_POST_PMD)==0);
    assert(power_users==1 && block_users==1);
    tavil.status_mask=0;
    configured=false;
    assert(t->event(t,NULL,SND_SOC_DAPM_PRE_PMU)==-EAGAIN);
    put_fail=1;
    assert(r->event(r,NULL,SND_SOC_DAPM_POST_PMD)==-EBUSY);
    assert(block_users==1 && tavil.zippo_mclk_votes[0]);
    zippo_tavil_rx_exit(&rtd);
    assert(tavil.zippo_rx_owner==&rtd && core.slim_tx_claims==0xffff);
    assert(!tavil.zippo_dapm_ready && !tavil.zippo_rx_afe_owned);
    put_fail=2;
    zippo_tavil_rx_exit(&rtd);
    assert(!block_users && bias_users==1 && ext_users==1);
    put_fail=5;
    zippo_tavil_rx_exit(&rtd);
    assert(!bias_users && !ext_users && !svs_users && power_users==1);
    put_fail=0;
    zippo_tavil_rx_exit(&rtd); empty();
    assert(zippo_tavil_rx_init(&rtd)==-EBUSY); /* Graph must be torn down. */
    reset_graph();
    puts("Tavil DAPM translated routes and staged MCLK ownership: PASS");
}
static void recovery_tests(void) {
    reset_graph();
    assert(zippo_tavil_rx_init(&rtd)==0);
    assert(zippo_tavil_prepare_dapm(&rtd)==0);
    configured=false; recovery_epoch++;
    u64 ticket=recovery_epoch;
    int sent=apply_calls, claims=claim_calls;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EINVAL);
    card.instantiated=true;
    card.runtimes[0]=&rtd; card.runtimes[1]=&fe; card.nruntimes=2;
    fe_dai.active=1;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EBUSY);
    assert(!card.pcm_mutex && apply_calls==sent);
    fe_dai.active=0; fe.pop_wait=true;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EBUSY);
    assert(!card.pcm_mutex && apply_calls==sent);
    fe.pop_wait=false;
    assert(zippo_tavil_recover_afe(&other,ticket)==-ENODEV);
    comp.active=1;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EBUSY);
    comp.active=0; tavil.zippo_mclk_votes[0]=1;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EBUSY);
    tavil.zippo_mclk_votes[0]=0;
    tx_chs[5].ch_h++;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ESTALE);
    tx_chs[5].ch_h--; ifd.laddr++;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ESTALE);
    ifd.laddr--; core.slim_rx_claims=0xfe;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ESTALE);
    core.slim_rx_claims=0xff; ready_err=-ENETRESET;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ENETRESET);
    ready_err=0; idle_err=-EBUSY;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EBUSY);
    idle_err=0; core.dev_up=false;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ENETRESET);
    core.dev_up=true;
    assert(zippo_tavil_recover_afe(&rtd,ticket-1)==-ESTALE);
    assert(apply_calls==sent && claim_calls==claims);
    apply_err=-EAGAIN;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EAGAIN);
    assert(!configured && claim_calls==claims);
    apply_err=0;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==0);
    assert(configured && claim_calls==claims);
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-EALREADY);
    configured=false; ticket=++recovery_epoch; invalidate=true;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ENETRESET);
    invalidate=false;
    assert(zippo_tavil_recover_afe(&rtd,ticket)==-ESTALE);
    assert(zippo_tavil_recover_afe(&rtd,recovery_epoch)==0);
    zippo_tavil_bus_down(&tavil);
    assert(tavil.zippo_bus_lost && !configured);
    assert(zippo_tavil_recover_afe(&rtd,recovery_epoch)==-ENETRESET);
    struct snd_soc_dapm_widget *w=find_widget("MCLK");
    assert(w->event(w,NULL,SND_SOC_DAPM_PRE_PMU)==-EAGAIN);
    assert(claim_calls==claims && !power_users);
    zippo_tavil_rx_exit(&rtd); empty();
    card.instantiated=false; reset_graph();
    assert(zippo_tavil_rx_init(&rtd)==-ENETRESET);
    assert(!card.pcm_mutex);
    puts("Tavil card-wide quiescent APR-only recovery and physical reset fence: PASS");
}
static void composed_bind_tests(void) {
    struct zippo_link_set set = {};
    struct snd_soc_pcm_runtime bound = rtd;
    struct snd_card alsa = {};
    struct snd_pcm_substream front={&fe, SNDRV_PCM_STREAM_PLAYBACK};
    set.links[ZIPPO_SLIM0_RX]=link;
    set.links[ZIPPO_SLIM0_RX].init=zippo_tavil_bind_rx;
    bound.dai_link=&set.links[ZIPPO_SLIM0_RX];
    card.dai_link=set.links; card.num_links=ZIPPO_NUM_LINKS;
    card.snd_card=&alsa;
    zippo_tavil_recovery_init(&set.recovery);
    reset_graph();
    claim_err=-EIO;
    int claims=claim_calls;
    assert(zippo_tavil_bind_rx(&bound)==-EIO);
    assert(claim_calls==claims+1 && !listener);
    empty();
    claim_err=0;
    route_err=-EIO;
    assert(zippo_tavil_bind_rx(&bound)==-EIO);
    assert(tavil.zippo_dapm_attempted && !tavil.zippo_dapm_ready && !listener);
    empty();
    /* ASoC would now tear down the component graph, not retry it. */
    reset_graph(); route_err=0; register_err=-ENOMEM;
    assert(zippo_tavil_bind_rx(&bound)==-ENOMEM);
    assert(!listener && !set.recovery.rtd);
    empty();
    reset_graph(); register_err=0;
    assert(zippo_tavil_bind_rx(&bound)==0);
    assert(tavil.zippo_dapm_ready && configured && listener);
    assert(zippo_tavil_bind_rx(&other)==-EBUSY);
    assert(tavil.zippo_rx_owner==&bound && configured);
    assert(!set.recovery.work.pending && register_calls==1);
    /* A reset-ready event is just a delayed wakeup, not a DSP call. */
    configured=false; recovery_epoch++;
    int sent=apply_calls;
    assert(listener->notifier_call(listener,0,NULL)==NOTIFY_OK);
    assert(set.recovery.work.pending && apply_calls==sent);
    run_delayed(&set.recovery.work); /* bind not instantiated yet */
    assert(set.recovery.work.pending && apply_calls==sent);
    card.instantiated=true;
    card.runtimes[0]=&bound; card.runtimes[1]=&fe; card.nruntimes=2;
    alsa.power=3; run_delayed(&set.recovery.work);
    assert(set.recovery.work.pending && apply_calls==sent);
    alsa.power=SNDRV_CTL_POWER_D0;
    fe_dai.active=1;
    while (set.recovery.work.pending) run_delayed(&set.recovery.work);
    assert(!set.recovery.attempts && apply_calls==sent && !configured);
    /* Close replenishes the budget; no forced XRUN or stream restart. */
    fe_dai.active=0;
    zippo_tavil_fe_ops.shutdown(&front);
    assert(set.recovery.work.pending);
    apply_err=-EAGAIN;
    run_delayed(&set.recovery.work);
    assert(set.recovery.work.pending && !configured);
    apply_err=0;
    run_delayed(&set.recovery.work);
    assert(configured && !set.recovery.work.pending);
    configured=false; recovery_epoch++;
    listener->notifier_call(listener,0,NULL);
    capture_err=-ENETRESET;
    run_delayed(&set.recovery.work);
    assert(!set.recovery.work.pending);
    capture_err=0;
    listener->notifier_call(listener,0,NULL);
    assert(set.recovery.work.pending);
    /* Early cancellation must precede DAPM and owned RX teardown. */
    zippo_tavil_pre_exit_rx(&bound);
    assert(!listener && unregister_calls==1 && cancel_calls==1);
    assert(!set.recovery.rtd && !set.recovery.work.pending && tavil.zippo_rx_owner==&bound);
    zippo_tavil_fe_ops.shutdown(&front);
    assert(!set.recovery.work.pending);
    set.recovery.work.work.fn(&set.recovery.work.work);
    zippo_tavil_unbind_rx(&bound);
    assert(unregister_calls==1 && cancel_calls==1);
    empty();
    card.instantiated=false; card.nruntimes=0; card.dai_link=NULL; card.snd_card=NULL;
    puts("Tavil event worker, bounded retries, bind failure and early cancellation: PASS");
}
static void stream_gate_tests(void) {
    struct snd_pcm_substream front={&fe, SNDRV_PCM_STREAM_PLAYBACK};
    struct snd_pcm_substream back={&rtd, SNDRV_PCM_STREAM_PLAYBACK};
    struct snd_pcm_hw_params params={48000, 1, SNDRV_PCM_FORMAT_S16_LE};
    const struct snd_soc_ops *ops[] = {&zippo_tavil_fe_ops, &zippo_tavil_slim0_ops};
    struct snd_pcm_substream *streams[] = {&front, &back};
    for (unsigned i=0; i<2; i++) {
        struct snd_pcm_substream *sub=streams[i];
        card.instantiated=false; configured=true;
        assert(ops[i]->startup(sub)==-ENODEV);
        card.instantiated=true; configured=false;
        assert(ops[i]->startup(sub)==-ENETRESET);
        assert(ops[i]->prepare(sub)==-ENETRESET);
        assert(ops[i]->hw_params(sub,&params)==-ENETRESET);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_START)==-ENETRESET);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_RESUME)==-ENETRESET);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_PAUSE_RELEASE)==-ENETRESET);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_STOP)==0);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_SUSPEND)==0);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_PAUSE_PUSH)==0);
        assert(!get_map_calls && !set_map_calls);
        configured=true;
        assert(ops[i]->startup(sub)==0);
        assert(ops[i]->prepare(sub)==0);
        assert(ops[i]->hw_params(sub,&params)==0);
        assert(ops[i]->trigger(sub,SNDRV_PCM_TRIGGER_START)==0);
    }
    assert(get_map_calls==1 && set_map_calls==1);
    configured=false; card.instantiated=false;
    puts("Tavil frontend/backend admission and teardown during reset: PASS");
}
int main(void)
{
    tavil.dev = &dev; tavil.wcd9xxx = &core; tavil.component = &comp;
    tavil.intf_type = WCD9XXX_INTERFACE_TYPE_SLIMBUS;
    tavil.slimbus_slave_cfg = (struct afe_param_cdc_slimbus_slave_cfg)
        {1, 0x02500100, 0x0217, 0, 16};

    assert(zippo_tavil_rx_init(NULL) == -EINVAL);
    link.id = MSM_BACKEND_DAI_SLIMBUS_0_TX;
    assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    link.id = MSM_BACKEND_DAI_SLIMBUS_0_RX;
    cpu.id = SLIMBUS_0_TX; assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    cpu.id = SLIMBUS_0_RX;
    codec_drv.name = "tavil_rx2"; assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    codec_drv.name = "tavil_rx1";
    codec.id = AIF1_PB + 1; assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    codec.id = AIF1_PB;
    comp.driver = &foreign_driver; assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    comp.driver = &soc_codec_dev_tavil;
    assert(zippo_tavil_rx_init(&rtd) == -ENODEV);
    tavil.zippo_rx_ready = true;
    tavil.component = NULL; assert(zippo_tavil_rx_init(&rtd) == -ENODEV);
    tavil.component = &comp;
    tavil.intf_type = 0; assert(zippo_tavil_rx_init(&rtd) == -ENODEV);
    tavil.intf_type = WCD9XXX_INTERFACE_TYPE_SLIMBUS;
    parent.drvdata = NULL; assert(zippo_tavil_rx_init(&rtd) == -ENODEV);
    parent.drvdata = &core;
    slim.e_addr[1] = 0; assert(zippo_tavil_rx_init(&rtd) == -ENODEV);
    slim.e_addr[1] = 1;
    tavil.slimbus_slave_cfg.device_enum_addr_lsw = 1;
    assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    tavil.slimbus_slave_cfg.device_enum_addr_lsw = 0x02500100;
    for (missing_payload = 0; missing_payload < 4; missing_payload++)
        assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    missing_payload = -1;
    core.num_rx_port = 7; assert(zippo_tavil_rx_init(&rtd) == -EINVAL);
    core.num_rx_port = 8;
    core.slim_tx_claims = 1;
    assert(zippo_tavil_rx_init(&rtd) == -EBUSY);
    zippo_tavil_rx_exit(&rtd);
    assert(core.slim_tx_claims == 1);
    core.slim_tx_claims = 0;
    tx_chs[13].list.linked = true;
    assert(zippo_tavil_rx_init(&rtd) == -EBUSY);
    assert(tx_chs[13].list.linked);
    tx_chs[13].list.linked = false;
    assert(!claim_calls && !release_calls && !apply_calls && !clear_calls);
    empty();

    claim_err = -EIO;
    assert(zippo_tavil_rx_init(&rtd) == -EIO);
    assert(claim_calls == 1 && !release_calls && !apply_calls && !clear_calls);
    empty();
    leave_claims = true;
    assert(zippo_tavil_rx_init(&rtd) == -EIO);
    assert(release_calls == 1 && !apply_calls && !clear_calls);
    empty();
    release_err = -EBUSY;
    assert(zippo_tavil_rx_init(&rtd) == -EIO);
    assert(tavil.zippo_rx_owner == &rtd && core.slim_rx_claims == 1);
    assert(zippo_tavil_rx_init(&other) == -EBUSY);
    zippo_tavil_rx_exit(&other);
    assert(core.slim_rx_claims == 1);
    release_err = 0; zippo_tavil_rx_exit(&rtd); empty();
    claim_err = 0; leave_claims = false;

    apply_err = -EAGAIN;
    assert(zippo_tavil_rx_init(&rtd) == -EAGAIN);
    assert(apply_calls == 1 && clear_calls == 1);
    empty();
    apply_err = 0; invalidate = true;
    assert(zippo_tavil_rx_init(&rtd) == -ENETRESET);
    assert(apply_calls == 2 && clear_calls == 2);
    empty();
    invalidate = false;

    assert(zippo_tavil_rx_init(&rtd) == 0);
    assert(configured && tavil.zippo_rx_owner == &rtd && tavil.zippo_rx_afe_owned);
    assert(zippo_tavil_rx_init(&rtd) == -EBUSY);
    assert(zippo_tavil_rx_init(&other) == -EBUSY);
    zippo_tavil_rx_exit(&other);
    assert(configured && core.slim_tx_claims == 0xffff);
    release_err = -EBUSY; zippo_tavil_rx_exit(&rtd);
    assert(!configured && !tavil.zippo_rx_afe_owned && tavil.zippo_rx_owner == &rtd);
    release_err = 0; zippo_tavil_rx_exit(&rtd); empty();
    zippo_tavil_rx_exit(&rtd);
    assert(apply_calls == 3 && clear_calls == 3);
    assert(zippo_tavil_rx_init(&other) == 0);
    zippo_tavil_rx_exit(&other); empty();
    unsigned tx[16], rx[8];
    for (unsigned i = 0; i < 16; i++) tx[i] = 128 + i;
    for (unsigned i = 0; i < 8; i++) rx[i] = 144 + i;
    tavil.zippo_rx_ready = false;
    assert(tavil_set_channel_map(&codec, 16, tx, 8, rx) == -ENODEV);
    tavil.zippo_rx_ready = true;
    assert(zippo_tavil_rx_init(&rtd) == 0);
    assert(tavil_set_channel_map(&codec, 16, tx, 8, rx) == -EBUSY);
    zippo_tavil_rx_exit(&rtd); empty();
    assert(tavil_set_channel_map(&codec, 16, tx, 8, rx) == 0);
    assert(zippo_tavil_rx_init(&rtd) == -EBUSY);
    zippo_tavil_rx_exit(&rtd);
    assert(core.slim_tx_claims == 0xffff);
    mutex_lock(&tavil.zippo_rx_lock);
    mutex_lock(&tavil.codec_mutex);
    assert(wcd9xxx_deinit_slimslave(&core) == 0);
    mutex_unlock(&tavil.codec_mutex);
    mutex_unlock(&tavil.zippo_rx_lock);
    empty();
    puts("Tavil RX callback ownership, payload, rollback and retry: PASS");
    graph_and_clocks();
    composed_bind_tests();
    stream_gate_tests();
    recovery_tests();
    return 0;
}
"""

CARD = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define THIS_MODULE ((void *)1)
#define ZIPPO_NUM_LINKS 4
#define GFP_KERNEL 0
struct device_node { bool available; const char *model; int names; };
struct device { struct device_node *of_node; };
struct snd_soc_dai_link { int id; };
struct snd_soc_card {
    struct device *dev;
    void *owner;
    const char *name;
    struct snd_soc_dai_link *dai_link;
    int num_links;
};
static struct snd_soc_card storage;
static struct snd_soc_dai_link links[4];
static int released, retained, fail;
#define zippo_node_available(n) ((n)->available)
#define of_property_count_strings(n,k) ((n)->names)
#define of_property_read_string(n,k,p) ((*(p)=(n)->model) ? 0 : -EINVAL)
#define devres_open_group(d,p,g) (fail==1 ? NULL : (d))
#define devm_kzalloc(d,s,g) (fail==2 ? NULL : &storage)
#define devres_release_group(d,g) (++released)
#define devres_remove_group(d,g) (++retained)
static int zippo_tavil_prepare_links(struct device *d,
                                     struct snd_soc_dai_link **l, unsigned *n)
{
    assert(d && d->of_node->available);
    *l=links;
    *n=fail==4 ? 3 : 4;
    return fail==3 ? -ENODEV : 0;
}
"""
CARD_TEST = r"""
int main(void)
{
    struct device_node n={false,"sm8150-tavil-snd-card",1};
    struct device d={&n};
    struct snd_soc_card *out=&storage;
    assert(zippo_tavil_prepare_card(&d,NULL)==-EINVAL);
    assert(zippo_tavil_prepare_card(&d,&out)==-ENODEV && !out);
    n.available=true;
    n.names=2;
    assert(zippo_tavil_prepare_card(&d,&out)==-EINVAL && !out);
    n.names=1;
    n.model="foreign";
    assert(zippo_tavil_prepare_card(&d,&out)==-EINVAL && !out);
    n.model="sm8150-tavil-snd-card";
    for (fail=1;fail<=4;fail++) {
        assert(zippo_tavil_prepare_card(&d,&out)<0 && !out);
        assert(!retained);
    }
    assert(released==3);
    fail=0;
    assert(!zippo_tavil_prepare_card(&d,&out));
    assert(out==&storage && out->dev==&d && out->owner==THIS_MODULE);
    assert(!strcmp(out->name,n.model) && out->dai_link==links);
    assert(out->num_links==4 && retained==1 && released==3);
    puts("Inactive Tavil card construction and unwind: PASS");
    return 0;
}
"""


def main():
    c = CODEC.read_text()
    core = (ROOT / "sound/soc/soc-core.c").read_text()
    cleanup = section(core, "static void soc_cleanup_card_resources(", "static void snd_soc_unbind_card(")
    assert cleanup.index("rtd->dai_link->pre_exit(rtd)") < cleanup.index("snd_soc_dapm_shutdown(card)")
    s = SLIM.read_text()
    l = LINKS.read_text()
    source = "\n".join((
        PRE,
        section(c, "static void zippo_tavil_bus_down(", "#endif"),
        section(c, "enum zippo_tavil_supply {", "#endif"),
        section(s, "int zippo_tavil_slim0_direction(", "int zippo_tavil_slim0_fixup("),
        section(c, "static int zippo_tavil_claim_map_locked(", "#endif"),
        section(c, "static int tavil_set_channel_map(", "static int tavil_startup("),
        section(c, "enum zippo_tavil_mclk_step {", "#endif"),
        section(c, "static struct tavil_priv *zippo_tavil_rx_priv(", "#endif"),
        section(s, "#define ZIPPO_SLIM0_RATE", "int zippo_tavil_slim0_direction("),
        section(l, "enum zippo_link_index {", "/*\n * Start with the two regular"),
        section(l, "#define ZIPPO_RECOVERY_DELAY_MS", "static bool zippo_node_available("),
        s[s.index("static int zippo_tavil_stream_gate("):],
        MAIN,
    ))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "test.c"
        path.write_text(CARD + l[l.index("int zippo_tavil_prepare_card("):] + CARD_TEST)
        exe = pathlib.Path(tmp) / "card"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
        path.write_text(source)
        exe = pathlib.Path(tmp) / "test"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                        str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
