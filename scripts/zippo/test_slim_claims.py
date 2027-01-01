#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host regression test of the actual Zippo claim/group routines.

This deliberately mocks the bus/ALSA hardware. It does not test NGD or SSR.
"""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
BRIDGE = ROOT / "techpack/audio/soc/slim_compat_ds.c"
CODEC = ROOT / "techpack/audio/asoc/codecs/wcd9xxx-slimslave.c"


def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


PRE = r"""#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define CONFIG_ZIPPO_AUDIO_TAVIL 1
#define CONFIG_ZIPPO_AUDIO_SLIM_COMPAT 1
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define U8_MAX UINT8_MAX
#define EXPORT_SYMBOL(x)
#define DEFINE_MUTEX(x) int x
#define mutex_lock(x) do { assert(!*(x)); ++*(x); } while (0)
#define mutex_unlock(x) do { assert(*(x)==1); --*(x); } while (0)
#define pr_err(...) ((void)0)
enum slim_port_flow { SLIM_SRC, SLIM_SINK };
enum slim_ch_control { SLIM_CH_ACTIVATE, SLIM_CH_SUSPEND, SLIM_CH_REMOVE };
#define READ_ONCE(v) (v)
#define SLIM_DEVICE_STATUS_UP 1
struct slim_device { u8 laddr; int status; bool is_laddr_valid; void *compat_up; };
struct slim_ch { int dummy; };
static int stops;
static void rslim_stream_stop(void *p) { if (p) ++stops; }
#define SLIM_MAX_RX_PORTS 13
#define SLIM_MAX_TX_PORTS 16
#define WCD9XXX_SLIM_SLAVE_ADDR_TYPE_0 0
#define TAIKO_SB_PGD_OFFSET_OF_RX_SLAVE_DEV_PORTS 16
#define DECLARE_BITMAP(n,bits) unsigned long n[(bits+63)/64]
#define bitmap_zero(a,bits) memset(a,0,(bits)/8)
static bool test_bit(unsigned i, unsigned long *p) { return (* (p+i/64) & (1UL<<(i%64))) != 0; }
static void set_bit(unsigned i, unsigned long *p) { p[i/64] |= 1UL<<(i%64); }
static void clear_bit(unsigned i, unsigned long *p) { p[i/64] &= ~(1UL<<(i%64)); }
static bool test_and_set_bit(unsigned i, unsigned long *p) { bool b=test_bit(i,p); set_bit(i,p); return b; }
struct list_head { unsigned removed; };
static void list_del_init(struct list_head *l) { ++l->removed; }
struct wcd9xxx_ch { u32 sph, ch_num; u16 ch_h, port; struct list_head list; };
struct codec_type { int slim_slave_type; };
struct wcd9xxx { struct slim_device *slim; struct codec_type *codec_type; struct wcd9xxx_ch *rx_chs,*tx_chs; u32 num_rx_port,num_tx_port; unsigned long slim_rx_claims,slim_tx_claims; };
"""
MID = r"""
static int dslim_activate(struct slim_device *sb, struct dslim_grp *g) { (void)sb; g->stream=g; return 0; }
"""
MOCKS = r"""
static int calls, fail_at;
static int claim_port(u8 la, int idx, u32 *rh, enum slim_port_flow f) {
 if (++calls==fail_at) return -EIO;
 return slim_get_slaveport(la,idx,rh,f);
}
static int claim_query(struct slim_device *sb,u8 ch,u16 *h) {
 if (++calls==fail_at) return -EIO;
 return slim_query_ch(sb,ch,h);
}
#define slim_get_slaveport claim_port
#define slim_query_ch claim_query
"""
TESTS = r"""
#undef slim_get_slaveport
#undef slim_query_ch
static void assert_empty(void) {
 for (int i=0;i<256;i++) assert(!dslim_chs[i].used && !dslim_chs[i].owner && !dslim_grps[i].nchans);
 assert(!dslim_ch_lock);
}
int main(void) {
 struct slim_device up={.laddr=1,.status=SLIM_DEVICE_STATUS_UP,.is_laddr_valid=true};
 struct slim_device a={.laddr=1,.compat_up=&up}, b={.laddr=1};
 struct codec_type type={0};
 struct wcd9xxx_ch chans[24]={0};
 struct wcd9xxx c={&a,&type,chans,chans+8,8,16,0,0};
 unsigned rx[8],tx[16];
 u16 h,gh,cs[2]; u32 ph;
 struct slim_ch pr={0};
 for(int i=0;i<8;i++){rx[i]=144+i;chans[i].port=16+i;}
 for(int i=0;i<16;i++){tx[i]=128+i;chans[i+8].port=i;}
 for(fail_at=1;fail_at<=48;fail_at++){
  calls=0;
  assert(wcd9xxx_init_slimslave(&c,1,16,tx,8,rx)==-EIO);
  assert(!c.slim_rx_claims && !c.slim_tx_claims && c.num_rx_port==8 && c.num_tx_port==16);
  assert(c.rx_chs==chans && c.tx_chs==chans+8);
  for(int i=0;i<24;i++) assert(!chans[i].sph && !chans[i].ch_num && !chans[i].ch_h && !chans[i].list.removed);
  assert_empty();
 }
 fail_at=0; calls=0;
 tx[0]=rx[0]; assert(wcd9xxx_init_slimslave(&c,1,16,tx,8,rx)==-EINVAL && !calls);
 tx[0]=256; assert(wcd9xxx_init_slimslave(&c,1,16,tx,8,rx)==-EINVAL && !calls);
 tx[0]=128; assert(wcd9xxx_init_slimslave(&c,1,15,tx,8,rx)==-EINVAL && !calls);
 assert(slim_query_ch(&b,130,&h)==0);
 assert(wcd9xxx_init_slimslave(&c,1,16,tx,8,rx)==-EBUSY);
 assert(dslim_chs[130].owner==&b && !c.slim_rx_claims && !c.slim_tx_claims);
 assert(!slim_dealloc_ch(&b,h)); assert_empty();
 assert(!wcd9xxx_init_slimslave(&c,1,16,tx,8,rx));
 assert(c.slim_rx_claims==255 && c.slim_tx_claims==65535);
 assert(!zippo_slim_check_ready(&a));
 up.status=0; assert(zippo_slim_check_ready(&a)==-ENETRESET);
 up.status=SLIM_DEVICE_STATUS_UP; up.is_laddr_valid=false;
 assert(zippo_slim_check_ready(&a)==-ENETRESET);
 up.is_laddr_valid=true; up.laddr=2;
 assert(zippo_slim_check_ready(&a)==-ESTALE);
 up.laddr=1;
 assert(zippo_slim_check_ready(&b)==-ENODEV);
 assert(!zippo_slim_check_idle_claims(&a,128,24));
 assert(zippo_slim_check_idle_claims(&b,128,24)==-ESTALE);
 assert(zippo_slim_check_idle_claims(&a,128,25)==-ESTALE);
 assert(zippo_slim_check_idle_claims(&a,255,2)==-EINVAL);
 assert(!slim_alloc_ch(&a,&h));
 assert(zippo_slim_check_idle_claims(&a,128,24)==-EBUSY);
 assert(!slim_dealloc_ch(&a,h));
 assert(!zippo_slim_check_idle_claims(&a,128,24));
 assert(wcd9xxx_init_slimslave(&c,1,16,tx,8,rx)==-EBUSY);
 assert(slim_query_ch(&a,128,&h)==-EBUSY);
 assert(slim_query_ch(&b,128,&h)==-EBUSY);
 assert(slim_dealloc_ch(&b,128)==-EINVAL);
 assert(slim_alloc_ch(&b,&h)==0 && h==255);
 cs[0]=128; cs[1]=255;
 assert(slim_define_ch(&a,&pr,cs,2,true,&gh)==-EINVAL);
 cs[1]=128;
 assert(slim_define_ch(&a,&pr,cs,2,true,&gh)==-EINVAL);
 cs[1]=129;
 assert(slim_define_ch(&b,&pr,cs,2,true,&gh)==-EINVAL);
 assert(!slim_define_ch(&a,&pr,cs,2,true,&gh));
 assert(zippo_slim_check_idle_claims(&a,128,24)==-EBUSY);
 assert(slim_define_ch(&a,&pr,cs,2,true,&gh)==-EINVAL);
 assert(slim_dealloc_ch(&a,129)==-EBUSY);
 assert(!slim_get_slaveport(1,0,&ph,SLIM_SRC));
 assert(slim_connect_src(&b,ph,128)==-EINVAL);
 assert(!slim_connect_src(&a,ph,128));
 assert(!slim_disconnect_ports(&b,&ph,1) && dslim_chs[128].connected);
 assert(slim_control_ch(&b,gh,SLIM_CH_REMOVE,true)==-EINVAL);
 assert(!slim_control_ch(&a,gh,SLIM_CH_ACTIVATE,true));
 assert(!wcd9xxx_deinit_slimslave(&c));
 assert(stops==1 && !c.slim_rx_claims && !c.slim_tx_claims);
 assert(dslim_chs[255].owner==&b && !dslim_grps[128].nchans);
 for(int i=0;i<24;i++) assert(chans[i].list.removed==1);
 assert(!wcd9xxx_deinit_slimslave(&c));
 assert(!slim_dealloc_ch(&b,h)); assert_empty();
 assert(!wcd9xxx_init_slimslave(&c,1,16,tx,8,rx));
 assert(!slim_define_ch(&a,&pr,cs,2,true,&gh));
 assert(!slim_control_ch(&a,gh,SLIM_CH_ACTIVATE,true));
 dslim_release_channels(&a);
 assert(stops==2); assert_empty();
 puts("48 injected errors, validation, idle ownership, cached address, active group cleanup and retry passed");
}
"""


def main():
    bridge = BRIDGE.read_text()
    codec = CODEC.read_text()
    upstream = BRIDGE.with_name("slim_compat_up.c").read_text()
    source = (
        PRE
        + section(upstream, "int rslim_check_cached_laddr(", "#endif")
        + section(bridge, "/* data channels */", "static unsigned int dslim_rate")
        + MID
        + section(bridge, "int slim_control_ch(", "/*\n * Manager (host-owned)")
        + MOCKS
        + section(codec, "struct wcd9xxx_slim_sch", "/* Enable slimbus slave device for RX path */")
        + TESTS
    )
    with tempfile.TemporaryDirectory() as work:
        path = pathlib.Path(work) / "claims.c"
        exe = pathlib.Path(work) / "claims"
        path.write_text(source)
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-parameter", str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
