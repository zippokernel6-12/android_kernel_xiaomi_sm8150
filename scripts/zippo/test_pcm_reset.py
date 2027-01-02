#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the actual PCM reset helpers with a mocked ALSA/ASM boundary."""
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = (ROOT / "techpack/audio/asoc/msm-pcm-q6-v2.c").read_text()


def section(start, end):
    return SRC[SRC.index(start):SRC.index(end, SRC.index(start))]


PRE = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <errno.h>
#include <stdio.h>
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v, x) ((v) = (x))
#define container_of(p, t, f) ((t *)((char *)(p) - offsetof(t, f)))
#define spin_lock_irqsave(l, f) do { (f) = 0; assert(!*(l)); *(l) = 1; } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(f); assert(*(l)); *(l) = 0; } while (0)
#define atomic_set(p, v) (*(p) = (v))
#define clear_bit(n, p) (*(p) &= ~(1UL << (n)))
#define set_bit(n, p) (*(p) |= 1UL << (n))
#define test_bit(n, p) ((*(p) >> (n)) & 1)
#define WARN_ON_ONCE(x) assert(!(x))
#define pr_debug(...) ((void)0)
enum { CMD_EOS, CMD_PAUSE, STOPPED };
enum { SNDRV_PCM_TRIGGER_START, SNDRV_PCM_TRIGGER_RESUME,
       SNDRV_PCM_TRIGGER_PAUSE_RELEASE, SNDRV_PCM_TRIGGER_STOP,
       SNDRV_PCM_TRIGGER_SUSPEND, SNDRV_PCM_TRIGGER_PAUSE_PUSH };
enum { SNDRV_PCM_STREAM_PLAYBACK, SNDRV_PCM_STREAM_CAPTURE };
typedef unsigned long snd_pcm_uframes_t;
#define SNDRV_PCM_POS_XRUN ((snd_pcm_uframes_t)-1)
struct work_struct { bool pending; };
struct snd_pcm_runtime { void *private_data; };
struct snd_pcm_substream {
    struct snd_pcm_runtime *runtime;
    int stream;
};
struct msm_audio {
    struct snd_pcm_substream *substream;
    bool closing, reset_event, reset_notify;
    int reset_lock, start, enabled;
    struct work_struct reset_work;
    unsigned long cmd_pending;
    unsigned pcm_irq_pos, pcm_size, pcm_count;
    void *audio_client;
};
static struct { int eos_wait, write_wait, read_wait; } the_locks;
static int xrun, sends, prepared, queued, cancels;
static bool reset_during_send;
static void msm_pcm_latch_reset(struct msm_audio *);
static struct msm_audio *during_send;
static void wake_up(int *p) { ++*p; }
static void schedule_work(struct work_struct *w)
{
    assert(!w->pending);
    w->pending = true;
    ++queued;
}
static void cancel_work_sync(struct work_struct *w)
{
    w->pending = false;
    ++cancels;
}
static void snd_pcm_stop_xrun(struct snd_pcm_substream *s)
{
    struct msm_audio *p = s->runtime->private_data;
    assert(!p->reset_lock && p->reset_event && !p->closing);
    ++xrun;
}
static int q6asm_run_nowait(void *ac, int a, int b, int c)
{
    (void)ac; (void)a; (void)b; (void)c;
    ++sends;
    if (reset_during_send)
        msm_pcm_latch_reset(during_send);
    return 0;
}
static int q6asm_cmd_nowait(void *ac, int cmd)
{
    (void)ac; (void)cmd;
    ++sends;
    if (reset_during_send)
        msm_pcm_latch_reset(during_send);
    return 0;
}
static int msm_pcm_playback_prepare(struct snd_pcm_substream *s)
{
    (void)s;
    ++prepared;
    return 0;
}
static int msm_pcm_capture_prepare(struct snd_pcm_substream *s)
{
    return msm_pcm_playback_prepare(s);
}
static unsigned long bytes_to_frames(struct snd_pcm_runtime *r, unsigned n)
{
    (void)r;
    return n / 4;
}
"""

TEST = r"""
static void run_reset(struct msm_audio *p)
{
    assert(p->reset_work.pending);
    p->reset_work.pending = false;
    msm_pcm_reset_work(&p->reset_work);
}
int main(void)
{
    struct msm_audio p = { .pcm_size = 4096, .pcm_irq_pos = 512 };
    struct snd_pcm_runtime r = { .private_data = &p };
    struct snd_pcm_substream sub = { .runtime = &r };
    p.substream = &sub;
    during_send = &p;
    /* Reset before RUN: no work on a partially opened substream. */
    msm_pcm_latch_reset(&p);
    assert(p.reset_event && !queued && !xrun && !sends);
    assert(p.pcm_irq_pos == 512);
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_START) == -ENETRESET);
    assert(msm_pcm_prepare(&sub) == -ENETRESET && !prepared);
    assert(msm_pcm_pointer(&sub) == SNDRV_PCM_POS_XRUN);
    assert(the_locks.eos_wait == 1 && the_locks.read_wait == 1 &&
           the_locks.write_wait == 1);
    /* New client, reset while RUN is in flight, before its ACK. */
    p = (struct msm_audio){ .substream = &sub, .pcm_size = 4096,
                            .pcm_irq_pos = 512 };
    assert(msm_pcm_prepare(&sub) == 0 && prepared == 1);
    assert(msm_pcm_pointer(&sub) == 128);
    reset_during_send = true;
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_START) == -ENETRESET);
    reset_during_send = false;
    assert(p.reset_event && queued == 1 && !xrun && sends == 1);
    msm_pcm_latch_reset(&p);
    assert(queued == 1);
    run_reset(&p);
    assert(xrun == 1 && p.pcm_irq_pos == 512);
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_STOP) == 0);
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_RESUME) == -ENETRESET);
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_PAUSE_RELEASE) == -ENETRESET);
    sub.stream = SNDRV_PCM_STREAM_CAPTURE;
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_SUSPEND) == 0);
    assert(p.enabled == STOPPED && sends == 1);
    /* A reset racing EOS clears the pending command and returns local STOP. */
    sub.stream = SNDRV_PCM_STREAM_PLAYBACK;
    p = (struct msm_audio){ .substream = &sub };
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_START) == 0);
    reset_during_send = true;
    assert(msm_pcm_trigger(&sub, SNDRV_PCM_TRIGGER_STOP) == 0);
    reset_during_send = false;
    assert(!p.cmd_pending && p.reset_work.pending && queued == 2);
    msm_pcm_reset_close(&p);
    assert(p.closing && !p.substream && !p.reset_work.pending && cancels == 1);
    msm_pcm_latch_reset(&p);
    assert(queued == 2 && xrun == 1);
    /* Close before the first RESET also prevents work submission. */
    p = (struct msm_audio){ .substream = &sub };
    assert(msm_pcm_reset_arm(&p) == 0);
    msm_pcm_reset_close(&p);
    msm_pcm_latch_reset(&p);
    assert(queued == 2 && !p.reset_work.pending && p.reset_event);
    puts("PCM reset regression: passed");
    return 0;
}
"""

helpers = section("static void msm_pcm_reset_work(", "static void msm_pcm_route_event_handler(")
trigger = section("static int msm_pcm_reset_trigger(", "static int msm_pcm_open(")
pointer = section("static int msm_pcm_prepare(", "static int msm_pcm_mmap(")
# These are source-order checks, not a concurrency or transport simulation.
event = section("static void event_handler(", "static struct msm_pcm_channel_map *msm_pcm_get_chmap(")
assert event.index("opcode != RESET_EVENTS") < event.index("switch (opcode)")
reset = event[event.index("case RESET_EVENTS:"):event.index("default:", event.index("case RESET_EVENTS:"))]
assert "msm_pcm_latch_reset(prtd)" in reset
assert "snd_pcm_period_elapsed" not in reset and "pcm_irq_pos" not in reset
op = section("static int msm_pcm_open(", "static int msm_pcm_playback_copy(")
assert op.index("INIT_WORK") < op.index("q6asm_audio_client_alloc")
assert "reset_event = false" not in op
for stream, end in (("playback", "static int msm_pcm_capture_copy("),
                    ("capture", "static int msm_pcm_copy(")):
    close = section(f"static int msm_pcm_{stream}_close(", end)
    assert close.index("msm_pcm_reset_close(prtd)") < close.index("q6asm_audio_client_free(")
    assert close.index("msm_pcm_reset_close(prtd)") < close.index("mutex_lock(&pdata->lock)")
for stream, count, end in (("playback", "out_count", "static void msm_pcm_playback_wait_eos("),
                           ("capture", "in_count", "static int msm_pcm_capture_close(")):
    copy = section(f"static int msm_pcm_{stream}_copy(", end)
    assert f"READ_ONCE(prtd->reset_event) ||" in copy
    assert f"atomic_read(&prtd->{count})" in copy
    assert copy.count("READ_ONCE(prtd->reset_event)") >= 4
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / "reset.c"
    exe = path.with_suffix("")
    path.write_text(PRE + helpers + trigger + pointer + TEST)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)


# Compile the actual lower-layer allocation and contiguous unmap paths.
asm = (ROOT / "techpack/audio/dsp/q6asm.c").read_text()


def function(signature):
    start = asm.rindex(signature)
    return asm[start:asm.index("\n}", start) + 2] + "\n"


mock = r"""
#include <assert.h>
#include <limits.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#define OUT 1
#define dev_vdbg(dev,...) ((void)(dev))
#define ASM_ACTIVE_STREAMS_ALLOWED 1
#define SYNC_IO_MODE 1
#define LEGACY_PCM_MODE 0
#define kzalloc(n, f) calloc(1, n)
#define kfree free
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define atomic_set(p,v) (*(p)=(v))
#define atomic_read(p) (*(p))
#define mutex_init(p) (*(p)=1)
#define spin_lock_init mutex_init
#define init_waitqueue_head mutex_init
#define mutex_lock(p) assert(++*(p)==1)
#define mutex_unlock(p) assert(--*(p)==0)
#define spin_lock_irqsave(p,f) do { (f)=0; mutex_lock(p); } while (0)
#define spin_unlock_irqrestore(p,f) do { (void)(f); mutex_unlock(p); } while (0)
typedef void (*app_cb)(void);
typedef unsigned long phys_addr_t;
struct list_head { struct list_head *next, *prev; };
#define INIT_LIST_HEAD(h) ((h)->next=(h)->prev=(h))
#define list_for_each_safe(p,n,h) for (p=(h)->next,n=p->next;p!=(h);p=n,n=p->next)
#define list_entry(p,t,m) ((t *)(p))
#define list_del(p) do { (p)->prev->next=(p)->next; (p)->next->prev=(p)->prev; } while (0)
struct asm_buffer_node { struct list_head list; phys_addr_t buf_phys_addr; unsigned mmap_hdl; };
struct audio_buffer { phys_addr_t phys; void *data, *dma_buf; unsigned size, actual_size, used; };
struct audio_port_data {
    struct list_head mem_map_handle;
    int lock, dsp_lock;
    unsigned max_buf_cnt, cpu_buf, dsp_buf;
    unsigned tmp_hdl;
    struct audio_buffer *buf;
};
struct audio_client {
    void *dev;
    int session, cmd_wait, time_wait, mem_wait, time_flag, reset, cmd_lock;
    int cmd_state, cmd_state_pp, mem_state, unmap_cb_success;
    unsigned mmap_token, mmap_opcode;
    unsigned path_delay, io_mode, perf_mode, stream_id;
    app_cb cb;
    void *priv, *fptr_cache_ops, *mmap_apr;
    struct audio_port_data port[2];
};
static struct { int session_lock; struct audio_client *ac; uint16_t mmap_sequence; } session[2];
static int session_lock, mode, topology, retired, sends;
static struct { void *apr; } this_mmap;
static int q6asm_session_register(struct audio_client *ac)
{
    assert(ac->session == 1 && session[1].ac == ac);
    assert(ac->cmd_wait && ac->time_wait && ac->mem_wait && ac->cmd_lock);
    assert(ac->port[1].dsp_lock && ac->port[0].mem_map_handle.next);
    if (mode == 1) ac->reset = 1;
    return mode == 3 ? -EINVAL : 0;
}
static int send_asm_custom_topology(struct audio_client *ac)
{
    ++topology;
    if (mode == 2) ac->reset = 1;
    return 0;
}
static void q6asm_session_deregister(struct audio_client *ac)
{
    assert(ac->reset);
    ++retired;
}
static void q6asm_session_free(struct audio_client *ac)
{
    session[1].ac = NULL;
    free(ac);
}
typedef uint16_t u16;
typedef uint32_t u32;
union asm_token_struct {
    struct { uint8_t stream_id, session_id, buf_index, flags; } _token;
    u32 token;
};
struct apr_hdr { unsigned opcode, token; };
#define WRITE_ONCE(v,x) ((v)=(x))
#define APR_BASIC_RSP_RESULT 43
#define ASM_CMDRSP_SHARED_MEM_MAP_REGIONS 44
#define ASM_CMD_ADD_TOPOLOGIES 45
struct avs_cmd_shared_mem_unmap_regions { struct apr_hdr hdr; unsigned mem_map_handle; };
#define ASM_CMD_SHARED_MEM_UNMAP_REGIONS 42
#define q6asm_add_mmaphdr(ac,h,size,dir) do { (void)(size); (h)->token=((ac)->session<<8); } while (0)
#define READ_ONCE(v) (v)
#define PAGE_ALIGN(v) (((v)+4095U)&~4095U)
#define lower_32_bits(v) ((uint32_t)(v))
#define msm_audio_populate_upper_32_bits(v) 0
#define ADSP_MEMORY_MAP_SHMEM8_4K_POOL 1
#define ASM_CMD_SHARED_MEM_MAP_REGIONS 41
#define IN 0
#define U32_MAX UINT_MAX
#define lockdep_assert_held(p) assert(*(p))
#define PAGE_SIZE 4096
#define kcalloc(n,s,f) calloc(n,s)
#define list_empty(h) ((h)->next==(h))
enum { READDONE_IDX_BUFADD_LSW, READDONE_IDX_BUFADD_MSW,
       READDONE_IDX_OFFSET, READDONE_IDX_SIZE };
static int allocs, releases, fail_at, check_detach;
static struct audio_port_data *watched;
static int msm_audio_ion_alloc(void **dma, unsigned size, phys_addr_t *phys,
                               size_t *len, void **data)
{
    assert(!session[1].session_lock && !watched->buf);
    if (++allocs==fail_at) return -ENOMEM;
    *dma=*data=calloc(1,size);
    *phys=123+4096*allocs;
    *len=size;
    return 0;
}
static void msm_audio_ion_free(void *dma)
{
    assert(!session[1].session_lock && !watched->buf);
    ++releases;
    free(dma);
}
typedef unsigned char u8;
struct avs_cmd_shared_mem_map_regions {
    struct apr_hdr hdr;
    unsigned mem_pool_id, num_regions, property_flag;
};
struct avs_shared_map_region_payload { unsigned shm_addr_lsw, shm_addr_msw, mem_size_bytes; };
static void list_add_tail(struct list_head *node, struct list_head *head)
{
    node->prev=head->prev;
    node->next=head;
    head->prev->next=node;
    head->prev=node;
}
#define adsp_err_get_lnx_err_code(x) (-EINVAL)
#define wait_event_timeout(q,cond,t) (!!(cond))
static int apr_send_pkt(void *handle, uint32_t *data)
{
    struct audio_client *ac = handle;
    assert(data && !ac->reset);
    if (*data == ASM_CMD_SHARED_MEM_MAP_REGIONS) {
        if (mode == 8) ac->reset=1;
        else if (mode == 9) ac->mem_state=2;
        else if (mode != 10) {
            ac->mem_state=0;
            ac->port[0].tmp_hdl=77;
        }
        return 0;
    }
    if (check_detach)
        assert(!watched->buf && !watched->max_buf_cnt &&
               !watched->cpu_buf && !watched->dsp_buf && !session[1].session_lock);
    assert(!ac->unmap_cb_success);
    ++sends;
    if (mode == 4) ac->reset = 1;
    else {
        ac->mem_state = 0;
        ac->unmap_cb_success = mode != 5;
    }
    return 0;
}
"""
check = r"""
int main(void)
{
    for (mode=1; mode<=3; ++mode) {
        assert(!q6asm_audio_client_alloc(NULL, NULL));
        assert(!session_lock && !session[1].session_lock && !session[1].ac);
    }
    assert(topology==1 && retired==2);
    for (mode=4; mode<=7; ++mode) {
        struct audio_client *ac=q6asm_audio_client_alloc(NULL, NULL);
        assert(ac);
        struct list_head *head=&ac->port[0].mem_map_handle;
        struct asm_buffer_node *node=calloc(1,sizeof(*node));
        node->buf_phys_addr=123;
        node->mmap_hdl=77;
        head->next=head->prev=&node->list;
        node->list.next=node->list.prev=head;
        ac->mmap_apr=ac;
        ac->unmap_cb_success=1;
        ac->reset=mode==6;
        this_mmap.apr=ac->reset ? NULL : ac;
        int rc=q6asm_memory_unmap(ac,123,0);
        assert(rc==(mode==7 ? 0 : mode==5 ? -EINVAL : -ENETRESET));
        assert(head->next==head && head->prev==head);
        q6asm_session_free(ac);
    }
    assert(sends==3);
    for (mode=8; mode<=15; ++mode) {
        struct audio_client *ac=q6asm_audio_client_alloc(NULL, NULL);
        assert(ac);
        ac->cmd_lock=ac->port[0].lock=0;
        ac->mmap_apr=this_mmap.apr=ac;
        struct audio_port_data *port=&ac->port[0];
        port->buf=calloc(2,sizeof(*port->buf));
        port->max_buf_cnt=2;
        port->buf[0].phys=123;
        port->buf[1].phys=4219;
        struct list_head *head=&port->mem_map_handle;
        mutex_lock(&ac->cmd_lock);
        int rc=q6asm_memory_map_regions(ac,0,4096,2,mode==12);
        mutex_unlock(&ac->cmd_lock);
        assert(rc==(mode==8 ? -ENETRESET : mode==9 ? -EINVAL :
                    mode==10 ? -ETIMEDOUT : 0));
        if (!rc) {
            assert(head->next!=head && head->next!=head->prev);
            ac->unmap_cb_success=1;
            if (mode==12) {
                assert(!q6asm_audio_client_buf_free_contiguous(0,ac));
                assert(!port->buf);
            } else {
                int scenario=mode;
                ac->reset=scenario==11;
                if (ac->reset) ac->mmap_apr=NULL;
                if (scenario==13) mode=4;
                if (scenario==14) mode=5;
                int result=q6asm_memory_unmap_regions(ac,0,port->buf);
                assert(result==(scenario==15 ? 0 : scenario==14 ? -EINVAL : -ENETRESET));
                mode=scenario;
                INIT_LIST_HEAD(head);
            }
        }
        assert(head->next==head && head->prev==head && !ac->cmd_lock);
        free(port->buf);
        q6asm_session_free(ac);
    }
    assert(sends==7);
    mode=16;
    struct audio_client *client=q6asm_audio_client_alloc(NULL,NULL);
    client->cmd_lock=client->port[0].lock=client->port[1].lock=0;
    client->mmap_apr=this_mmap.apr=client;
    watched=&client->port[0];
    check_detach=1;
    assert(q6asm_audio_client_buf_alloc_contiguous(0,client,0,2)==-EINVAL);
    assert(q6asm_audio_client_buf_alloc(0,client,4096,0)==-EINVAL);
    fail_at=2;
    assert(q6asm_audio_client_buf_alloc(0,client,4096,2)==-ENOMEM);
    assert(!watched->buf && releases==1);
    fail_at=3;
    assert(q6asm_audio_client_buf_alloc_contiguous(0,client,4096,2)==-ENOMEM);
    assert(!watched->buf && !client->cmd_lock);
    for (int contiguous=0;contiguous<=1;++contiguous) {
        int (*allocate)(unsigned,struct audio_client *,unsigned,unsigned)=
            contiguous ? q6asm_audio_client_buf_alloc_contiguous : q6asm_audio_client_buf_alloc;
        int (*release)(unsigned,struct audio_client *)=
            contiguous ? q6asm_audio_client_buf_free_contiguous : q6asm_audio_client_buf_free;
        assert(!allocate(0,client,4096,2));
        assert(watched->buf && watched->max_buf_cnt==2);
        uint32_t size=0, idx=0;
        watched->cpu_buf=256;
        assert(!q6asm_is_cpu_buf_avail(IN,client,&size,&idx));
        assert(!q6asm_is_cpu_buf_avail_nolock(IN,client,&size,&idx));
        assert(q6asm_cpu_buf_release(IN,client)==-EINVAL);
        assert(q6asm_cpu_buf_release_nolock(IN,client)==-EINVAL);
        watched->cpu_buf=0;
        assert(q6asm_is_cpu_buf_avail(IN,client,&size,&idx)==watched->buf[0].data);
        assert(!q6asm_cpu_buf_release(IN,client));
        assert(q6asm_is_cpu_buf_avail_nolock(IN,client,&size,&idx)==watched->buf[0].data);
        assert(!q6asm_cpu_buf_release_nolock(IN,client));
        watched->cpu_buf=watched->dsp_buf=1;
        assert(!release(0,client) && !release(0,client));
        assert(!watched->buf && !watched->max_buf_cnt && !client->cmd_lock);
    }
    assert(releases==4);
    assert(q6asm_cpu_buf_release(IN,client)==-EINVAL);
    assert(q6asm_cpu_buf_release_nolock(IN,client)==-EINVAL);
    assert(q6asm_is_dsp_buf_avail(OUT,client)<0);
    assert(!client->port[0].lock && !client->port[1].lock);
    q6asm_session_free(client);
    struct audio_buffer sample={.phys=123,.size=4096,.actual_size=9,.used=1};
    u32 done[]={124,0,4,4092};
    assert(!q6asm_capture_done(&sample,done));
    done[0]=123;
    done[2]=UINT_MAX;
    assert(!q6asm_capture_done(&sample,done));
    done[2]=5;
    assert(!q6asm_capture_done(&sample,done));
    assert(sample.used && sample.actual_size==9);
    done[2]=4;
    assert(q6asm_capture_done(&sample,done));
    assert(!sample.used && sample.actual_size==4092);
    struct audio_client first={.session=1}, second={.session=1};
    struct apr_hdr hdr={ASM_CMD_SHARED_MEM_MAP_REGIONS,0x01000100};
    u32 reply[2]={ASM_CMD_SHARED_MEM_MAP_REGIONS,0};
    session[1].mmap_sequence=254;
    q6asm_mmap_arm(&first,&hdr);
    u32 old=hdr.token;
    q6asm_mmap_arm(&second,&hdr);
    assert(old!=hdr.token && hdr.token==0x01010100);
    assert(!q6asm_mmap_accept(&second,old,ASM_CMDRSP_SHARED_MEM_MAP_REGIONS,reply,4));
    assert(!q6asm_mmap_accept(&second,hdr.token,APR_BASIC_RSP_RESULT,reply,8));
    assert(!q6asm_mmap_accept(&second,hdr.token,APR_BASIC_RSP_RESULT,reply,4));
    assert(!q6asm_mmap_accept(&second,hdr.token,ASM_CMDRSP_SHARED_MEM_MAP_REGIONS,NULL,4));
    assert(q6asm_mmap_accept(&second,hdr.token,ASM_CMDRSP_SHARED_MEM_MAP_REGIONS,reply,4));
    assert(!q6asm_mmap_accept(&second,hdr.token,ASM_CMDRSP_SHARED_MEM_MAP_REGIONS,reply,4));
    hdr.opcode=ASM_CMD_SHARED_MEM_UNMAP_REGIONS;
    session[1].mmap_sequence=65535;
    q6asm_mmap_arm(&second,&hdr);
    assert(hdr.token==0x01000101);
    reply[1]=7;
    assert(!q6asm_mmap_accept(&second,hdr.token,APR_BASIC_RSP_RESULT,reply,8));
    reply[0]=hdr.opcode;
    assert(q6asm_mmap_accept(&second,hdr.token,APR_BASIC_RSP_RESULT,reply,8));
    assert(!q6asm_mmap_accept(&second,hdr.token,APR_BASIC_RSP_RESULT,reply,8));
    puts("ASM registration, region map and unmap regression: passed");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / "asm.c"
    exe = path.with_suffix("")
    path.write_text(mock + function("static void q6asm_mmap_arm(")
                    + function("static bool q6asm_mmap_accept(")
                    + function("static int q6asm_mmap_xfer(")
                    + function("static int q6asm_session_alloc(")
                    + function("struct audio_client *q6asm_audio_client_alloc(")
                    + function("int q6asm_memory_unmap(")
                    + function("static int q6asm_memory_map_regions(")
                    + function("static int q6asm_memory_unmap_regions(")
                    + function("static uint32_t q6asm_get_next_buf(")
                    + function("void *q6asm_is_cpu_buf_avail(")
                    + function("void *q6asm_is_cpu_buf_avail_nolock(")
                    + function("int q6asm_cpu_buf_release(")
                    + function("int q6asm_cpu_buf_release_nolock(")
                    + function("int q6asm_is_dsp_buf_avail(")
                    + function("static struct audio_buffer *q6asm_swap_buffers(")
                    + function("int q6asm_audio_client_buf_free(")
                    + function("int q6asm_audio_client_buf_free_contiguous(")
                    + function("int q6asm_audio_client_buf_alloc(")
                    + function("int q6asm_audio_client_buf_alloc_contiguous(")
                    + function("static bool q6asm_capture_done(") + check)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)


# Exercise owner accounting with the same APR service address after restart.
apr = (ROOT / "techpack/audio/ipc/apr.c").read_text()
owners = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <stdio.h>
typedef uint64_t u64;
typedef uint8_t u8;
#include <stdbool.h>
#define APR_MAX_PORTS 32
#define WRITE_ONCE(v,x) ((v)=(x))
#define READ_ONCE(v) (v)
#define smp_load_acquire(p) (*(p))
#define EXPORT_SYMBOL(sym)
static int readers, joins, calls, queued;
#define rcu_read_lock() (++readers)
#define rcu_read_unlock() (--readers)
#define synchronize_rcu() do { assert(!readers); ++joins; } while (0)
struct apr_client_data { void *expected; };
typedef int (*apr_fn)(struct apr_client_data *, void *);
#define ASM_ACTIVE_STREAMS_ALLOWED 3
#define DEFINE_MUTEX(n) int n
#define DEFINE_SPINLOCK(n) int n
#define mutex_lock(p) assert(++*(p)==1)
#define mutex_unlock(p) assert(--*(p)==0)
#define spin_lock_irqsave(p,f) do { (f)=0; mutex_lock(p); } while (0)
#define spin_unlock_irqrestore(p,f) do { (void)(f); mutex_unlock(p); } while (0)
#define pr_err(...) ((void)0)
#define pr_debug(...) ((void)0)
#define apr_tal_close(p) ((void)(p))
struct audio_client { void *apr, *apr2, *mmap_apr; int session, reset; };
static struct audio_client common_client;
struct apr_svc {
    int m_lock, svc_cnt, port_cnt, dest_id, client_id, id, need_reset;
    void *priv, *fn;
    apr_fn port_fn[APR_MAX_PORTS];
    void *port_priv[APR_MAX_PORTS];
    bool port_managed[APR_MAX_PORTS];
};
struct apr_client { int svc_cnt; void *handle; };
static struct apr_client client[1][1];
static struct apr_svc svc;
static int resets, registrations, inject, failed;
static void q6asm_mmap_reset(void);
"""
owners += asm[asm.index("#define ASM_MMAP_CAL"):asm.index("struct audio_session {")]
owners += apr[apr.index("static int apr_release_service("):apr.index("EXPORT_SYMBOL(apr_deregister_common)")]
owners += r"""
static void apr_reset(void *p)
{
    assert(!asm_mmap_lock && p == &svc);
    ++resets;
    memset(&svc,0,sizeof(svc));
    client[0][0].svc_cnt=0;
}
static void *register_mock(void)
{
    assert(!asm_mmap_lock && asm_mmap_mutex);
    if (failed) return NULL;
    ++registrations;
    assert(!svc.fn);
    svc.fn=&svc;
    svc.priv=&this_mmap;
    if (!svc.svc_cnt++) client[0][0].svc_cnt++;
    if (inject) q6asm_mmap_reset();
    return &svc;
}
#define apr_register(...) register_mock()
"""
owners += asm[asm.index("static int q6asm_mmap_get("):asm.index("static int q6asm_session_alloc(")]
owners += apr[apr.index("static void apr_dispatch_asm_port("):apr.index("\n}", apr.index("static void apr_dispatch_asm_port(")) + 2]
owners += r"""
static void queue_reset(void *p) { assert(p==&svc); ++queued; }
#define apr_reset(p) queue_reset(p)
"""
owners += apr[apr.index("static void apr_reset_port("):apr.index("\n}", apr.index("static void apr_reset_port(")) + 2]
owners += r"""
static int receive(struct apr_client_data *data, void *owner)
{
    assert(data->expected==owner && (readers || svc.m_lock));
    ++calls;
    return 0;
}
static void attach(int slot, void *owner)
{
    svc.port_managed[slot]=true;
    svc.port_fn[slot]=receive;
    svc.port_priv[slot]=owner;
    ++svc.port_cnt;
    if (!svc.svc_cnt++) ++client[0][0].svc_cnt;
}
typedef uint16_t u16;
#define atomic_read(p) (*(p))
#define q6asm_callback receive
static int fail_second;
static void *rtac;
#define rtac_set_asm_handle(id,handle) (rtac=(handle))
static struct apr_svc *apr_register_asm_port(apr_fn fn, u16 port, void *owner)
{
    assert(fn==receive);
    if (fail_second && (port & 255)==2) return NULL;
    attach((port >> 8)*8+(port & 255),owner);
    return &svc;
}
"""
owners += function("static void q6asm_session_deregister(")
owners += function("static int q6asm_session_register(")
owners += r"""
int main(void)
{
    struct audio_client old={0}, live={0};
    u64 t, current;
    failed=1;
    assert(q6asm_mmap_get(&old,1,NULL)==-ENODEV);
    failed=0;
    inject=1;
    assert(q6asm_mmap_get(&old,1,NULL)==-ENETRESET);
    assert(!this_mmap.users && !svc.svc_cnt && !svc.fn);
    inject=0;
    assert(!q6asm_mmap_get(&old,1,NULL));
    assert(!q6asm_mmap_get(&old,1,NULL));
    assert(q6asm_mmap_get(&live,1,NULL)==-EBUSY);
    assert(!q6asm_mmap_get(&common_client,ASM_MMAP_RTAC,&t));
    assert(this_mmap.users==2 && registrations==2);
    q6asm_mmap_reset();
    q6asm_mmap_reset();
    assert(resets==1 && !this_mmap.users && !common_client.mmap_apr);
    assert(!q6asm_mmap_get(&live,1,NULL));
    assert(live.mmap_apr==old.mmap_apr);
    assert(!q6asm_mmap_get(&common_client,ASM_MMAP_RTAC,&current));
    assert(!q6asm_mmap_get(&common_client,ASM_MMAP_CAL,NULL));
    assert(!q6asm_mmap_put(&old,1,NULL));
    assert(!q6asm_mmap_put(&common_client,ASM_MMAP_RTAC,&t));
    assert(this_mmap.users==3 && svc.svc_cnt==1);
    assert(!q6asm_mmap_put(&common_client,ASM_MMAP_RTAC,&current));
    assert(common_client.mmap_apr==&svc);
    assert(!q6asm_mmap_put(&common_client,ASM_MMAP_CAL,NULL));
    assert(!common_client.mmap_apr && this_mmap.users==1);
    svc.port_cnt=1;
    ++svc.svc_cnt;
    assert(apr_deregister_common(&svc,&old)==-EINVAL);
    assert(!q6asm_mmap_put(&live,1,NULL));
    assert(!q6asm_mmap_put(&live,1,NULL));
    assert(!svc.fn && svc.port_cnt==1 && svc.svc_cnt==1);
    assert(!apr_deregister(&svc));
    assert(!svc.svc_cnt && !client[0][0].svc_cnt);
    assert(!asm_mmap_lock && !asm_mmap_mutex);
    struct apr_client_data packet={.expected=&old};
    attach(9,&old);
    attach(10,&old);
    attach(17,&live);
    apr_dispatch_asm_port(&svc,9,&packet);
    assert(calls==1);
    apr_deregister_asm_ports(&svc,1,&live);
    assert(svc.svc_cnt==3 && svc.port_cnt==3);
    apr_deregister_asm_ports(&svc,1,&old);
    assert(!svc.port_fn[9] && !svc.port_priv[10] && svc.port_cnt==1);
    apr_dispatch_asm_port(&svc,10,&packet);
    assert(calls==1 && joins==2);
    packet.expected=&live;
    apr_dispatch_asm_port(&svc,17,&packet);
    assert(calls==2);
    mutex_lock(&svc.m_lock);
    apr_reset_port(&svc,17,&packet);
    apr_reset_port(&svc,17,&packet);
    mutex_unlock(&svc.m_lock);
    assert(queued==1 && calls==3 && !svc.port_priv[17]);
    apr_deregister_asm_ports(&svc,2,&live);
    assert(svc.svc_cnt==1 && joins==3);
    assert(!apr_deregister(&svc));
    attach(9,&live);
    apr_deregister_asm_ports(&svc,1,&old);
    assert(svc.port_cnt==1 && svc.port_priv[9]==&live);
    apr_deregister_asm_ports(&svc,1,&live);
    assert(!svc.svc_cnt && !svc.port_cnt && joins==5);
    live.session=1;
    fail_second=1;
    assert(q6asm_session_register(&live)==-EINVAL);
    assert(!svc.svc_cnt && !svc.port_fn[9] && !live.apr2 && !rtac);
    fail_second=0;
    failed=1;
    assert(q6asm_session_register(&live)==-EINVAL);
    assert(!svc.svc_cnt && !svc.port_priv[10] && !live.apr2 && !rtac);
    failed=0;
    assert(!q6asm_session_register(&live));
    assert(svc.svc_cnt==3 && svc.port_cnt==2 && rtac==&svc);
    q6asm_session_deregister(&live);
    assert(!svc.svc_cnt && !svc.port_cnt && !live.apr2 && !rtac);
    puts("ASM common and numbered APR ownership regression: passed");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / "owners.c"
    exe = path.with_suffix("")
    path.write_text(owners.replace("EXPORT_SYMBOL(apr_deregister);", ""))
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)


copy_period = section("static int msm_pcm_copy_capture_period(",
                      "static int msm_pcm_capture_copy(")
copy_mock = r"""
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#define __user
#define min_t(t,a,b) ((t)(a)<(t)(b) ? (t)(a) : (t)(b))
static int fault;
static int copy_to_user(void *dst, const char *src, unsigned long n)
{
    if (fault==1) return 1;
    memcpy(dst,src,n);
    return 0;
}
static int clear_user(char *dst, unsigned long n)
{
    if (fault==2) return 1;
    memset(dst,0,n);
    return 0;
}
"""
copy_test = r"""
int main(void)
{
    const char src[8]="abcdefgh";
    char dst[10]="0123456789";
    assert(!msm_pcm_copy_capture_period(dst+1,src,8,3,5,8));
    assert(!memcmp(dst,"0defgh\0\0\09",10));
    assert(!msm_pcm_copy_capture_period(dst+1,src,8,7,1,2));
    assert(dst[1]=='h' && !dst[2] && dst[3]=='f');
    assert(msm_pcm_copy_capture_period(dst,src,8,7,2,8)==-EINVAL);
    assert(msm_pcm_copy_capture_period(dst,src,8,~0U,0,8)==-EINVAL);
    assert(!msm_pcm_copy_capture_period(dst+1,src,8,8,0,99));
    assert(!memcmp(dst,"0\0\0\0\0\0\0\0\09",10));
    fault=1;
    assert(msm_pcm_copy_capture_period(dst,src,8,0,8,8)==-EFAULT);
    fault=2;
    assert(msm_pcm_copy_capture_period(dst,src,8,0,2,8)==-EFAULT);
    puts("PCM bounded capture copy regression: passed");
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / "copy.c"
    exe = path.with_suffix("")
    path.write_text(copy_mock + copy_period + copy_test)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
