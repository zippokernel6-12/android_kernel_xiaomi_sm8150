#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual inactive Tavil RX callbacks with mocked bus/DSP APIs."""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CODEC = ROOT / "techpack/audio/asoc/codecs/wcd934x/wcd934x.c"
SLIM = ROOT / "techpack/audio/asoc/zippo-tavil-slim0.c"

def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]

PRE = r"""#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define CONFIG_ZIPPO_AUDIO_TAVIL 1
#define CONFIG_ZIPPO_AUDIO_MACHINE_LINKS 1
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define WCD934X_RX_MAX 8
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
struct device { struct device *parent; void *drvdata; };
struct snd_soc_component_driver { int unused; };
static const struct snd_soc_component_driver soc_codec_dev_tavil, foreign_driver;
struct snd_soc_component {
    struct device *dev;
    const struct snd_soc_component_driver *driver;
    void *drvdata;
};
struct snd_soc_dai_driver { const char *name; };
struct snd_soc_dai {
    unsigned id;
    struct snd_soc_dai_driver *driver;
    struct snd_soc_component *component;
};
struct snd_soc_dai_link { unsigned num_cpus, num_codecs, id; };
struct snd_soc_pcm_runtime { struct snd_soc_dai_link *dai_link; struct snd_soc_dai **dais; };
#define snd_soc_rtd_to_cpu(rtd, i) ((rtd)->dais[i])
#define snd_soc_rtd_to_codec(rtd, i) ((rtd)->dais[(rtd)->dai_link->num_cpus + (i)])
#define snd_soc_component_get_drvdata(c) ((c)->drvdata)
#define dev_get_drvdata(d) ((d)->drvdata)
struct slim_device { u8 e_addr[6], laddr; };
struct wcd9xxx_ch { struct list_head list; };
struct wcd9xxx {
    struct slim_device *slim;
    struct wcd9xxx_ch *tx_chs, *rx_chs;
    unsigned num_tx_port, num_rx_port;
    unsigned long slim_rx_claims, slim_tx_claims;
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
struct tavil_priv {
    struct device *dev;
    struct wcd9xxx *wcd9xxx;
    struct snd_soc_component *component;
    int codec_mutex, zippo_rx_lock, intf_type;
    struct snd_soc_pcm_runtime *zippo_rx_owner;
    bool zippo_rx_ready, zippo_rx_afe_owned;
    struct { struct list_head wcd9xxx_ch_list; } dai[3];
    struct afe_param_cdc_slimbus_slave_cfg slimbus_slave_cfg;
};
static struct tavil_priv tavil;
static struct slim_device slim = { {0, 1, 0x50, 2, 0x17, 2}, 7 };
static struct wcd9xxx_ch tx_chs[16], rx_chs[8];
static struct wcd9xxx core = { &slim, tx_chs, rx_chs, 16, 8, 0, 0 };
static struct device parent = { NULL, &core }, dev = { &parent, NULL };
static struct snd_soc_component comp = { &dev, &soc_codec_dev_tavil, &tavil };
static struct snd_soc_dai_driver cpu_drv = {"q6"}, codec_drv = {"tavil_rx1"};
static struct snd_soc_dai cpu = {SLIMBUS_0_RX, &cpu_drv, NULL};
static struct snd_soc_dai codec = {AIF1_PB, &codec_drv, &comp};
static struct snd_soc_dai *dais[] = {&cpu, &codec};
static struct snd_soc_dai_link link = {1, 1, MSM_BACKEND_DAI_SLIMBUS_0_RX};
static struct snd_soc_pcm_runtime rtd = {&link, dais}, other = {&link, dais};
static int claim_calls, release_calls, apply_calls, clear_calls;
static int claim_err, release_err, apply_err, missing_payload = -1;
static bool leave_claims, invalidate, configured;
static int registers, page, aanc;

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
    return 0;
}
static int wcd9xxx_deinit_slimslave(struct wcd9xxx *c)
{
    assert(tavil.codec_mutex && tavil.zippo_rx_lock && c == &core);
    assert(!configured);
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
static bool zippo_afe_tavil_is_configured(void) { return configured; }
static void zippo_afe_clear_tavil_config(void) {
    assert(!tavil.codec_mutex && tavil.zippo_rx_lock);
    clear_calls++; configured = false;
}
"""

MAIN = r"""
static void empty(void) {
    assert(!core.slim_rx_claims && !core.slim_tx_claims);
    assert(!tavil.zippo_rx_owner && !tavil.zippo_rx_afe_owned && !configured);
    assert(list_empty(&tx_chs[13].list));
    assert(!tavil.codec_mutex && !tavil.zippo_rx_lock);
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
    return 0;
}
"""

def main():
    c = CODEC.read_text()
    s = SLIM.read_text()
    source = "\n".join((
        PRE,
        section(s, "int zippo_tavil_slim0_direction(", "int zippo_tavil_slim0_fixup("),
        section(c, "static int zippo_tavil_claim_map_locked(", "#endif"),
        section(c, "static int tavil_set_channel_map(", "static int tavil_startup("),
        section(c, "static void zippo_tavil_rx_cleanup(", "#endif"),
        section(c, "static struct tavil_priv *zippo_tavil_rx_priv(", "#endif"),
        MAIN,
    ))
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "test.c"
        path.write_text(source)
        exe = pathlib.Path(tmp) / "test"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
