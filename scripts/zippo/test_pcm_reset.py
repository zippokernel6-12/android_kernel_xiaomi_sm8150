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
