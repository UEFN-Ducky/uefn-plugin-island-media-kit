"""A music score is data scheduled in beats; rendering it is a pure function of the score.

``{bpm, bars, beats_per_bar, sample_rate, seed, tracks: [{instrument, gain, pan, notes: [{beat, dur, pitch, vel}]}],
duck: [{start, end}]}``. Beats count from 0 at the start; ``pitch`` is a MIDI note (drums ignore it).
The same score always gives the same bytes, so a preview and an export match. Pure Python: no
numpy, no ffmpeg, nothing from outside.
"""
from __future__ import annotations
import io
import math
import sys
import wave
from array import array

SAMPLE_RATE = 48000
MAX_BARS = 64
MAX_NOTES = 6000
BPM_RANGE = (40., 240.)
INSTRUMENTS = ("lead", "bass", "pad", "kick", "snare", "hat", "clap")


def beat_seconds(bpm):
    return 60. / float(bpm)


def snap_time(seconds, bpm, grid=1.):
    """The nearest beat line (``grid`` beats wide: 1 = beat, .5 = eighth, 4 = bar) to ``seconds``.
    At 128 bpm 4.1 s snaps to 4.21875 s."""
    step = beat_seconds(bpm) * float(grid)
    return math.floor(float(seconds) / step + .5) * step


def next_downbeat(seconds, bpm, beats_per_bar=4):
    """First bar line at or after ``seconds`` (a small tolerance keeps a time on a bar line there)."""
    bar = beat_seconds(bpm) * beats_per_bar
    return math.ceil(float(seconds) / bar - 1e-9) * bar


def score_seconds(score):
    return score["bars"] * score["beats_per_bar"] * beat_seconds(score["bpm"])


def total_samples(score):
    return int(round(score_seconds(score) * score["sample_rate"]))


def normalize(score):
    """Validate and fill a score; raises ValueError with a sentence the person can act on."""
    if not isinstance(score, dict):
        raise ValueError("A score is an object with bpm, bars and tracks.")
    try:
        bpm = float(score.get("bpm", 120))
        bars = int(score.get("bars", 16))
        bpb = int(score.get("beats_per_bar", 4))
        rate = int(score.get("sample_rate", SAMPLE_RATE))
        seed = int(score.get("seed", 1))
    except (TypeError, ValueError):
        raise ValueError("bpm, bars, beats_per_bar and sample_rate must be numbers.") from None
    if not BPM_RANGE[0] <= bpm <= BPM_RANGE[1]:
        raise ValueError("bpm must be between %d and %d." % BPM_RANGE)
    if not 1 <= bars <= MAX_BARS:
        raise ValueError("bars must be between 1 and %d." % MAX_BARS)
    if not 1 <= bpb <= 12:
        raise ValueError("beats_per_bar must be between 1 and 12.")
    if rate not in (22050, 44100, 48000):
        raise ValueError("sample_rate must be 22050, 44100 or 48000.")
    tracks, count = [], 0
    for raw in score.get("tracks") or []:
        inst = str((raw or {}).get("instrument") or "")
        if inst not in INSTRUMENTS:
            raise ValueError("Unknown instrument %r; use one of %s." % (inst, ", ".join(INSTRUMENTS)))
        notes = []
        for n in (raw.get("notes") or []):
            try:
                beat, dur = float(n["beat"]), float(n.get("dur", 1.))
                pitch, vel = int(n.get("pitch", 60)), float(n.get("vel", .8))
            except (KeyError, TypeError, ValueError):
                raise ValueError("Each note needs numeric beat, dur, pitch and vel.") from None
            if not (math.isfinite(beat) and math.isfinite(dur)) or beat < 0 or dur <= 0:
                raise ValueError("A note's beat must be 0 or more and its dur above 0.")
            notes.append(dict(beat=beat, dur=dur, pitch=min(127, max(0, pitch)), vel=min(1., max(0., vel))))
        count += len(notes)
        if count > MAX_NOTES:
            raise ValueError("A score holds at most %d notes." % MAX_NOTES)
        tracks.append(dict(instrument=inst, gain=min(2., max(0., float(raw.get("gain", .8)))),
                           pan=min(1., max(-1., float(raw.get("pan", 0)))), notes=notes))
    duck = []
    for region in score.get("duck") or []:
        start, end = (float(region[0]), float(region[1])) if isinstance(region, (tuple, list)) \
            else (float(region["start"]), float(region["end"]))
        if end > start >= 0:
            duck.append((start, end))
    return dict(bpm=bpm, bars=bars, beats_per_bar=bpb, sample_rate=rate, seed=seed, tracks=tracks, duck=duck)


class _Noise:
    """Deterministic white noise (a 32-bit LCG), so renders repeat exactly."""
    def __init__(self, seed):
        self.state = (seed * 2654435761 + 12345) & 0xFFFFFFFF

    def next(self):
        self.state = (self.state * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.state / 2147483648. - 1.


def midi_hz(pitch):
    return 440. * 2 ** ((pitch - 69) / 12.)


def voice(inst, pitch, seconds, vel, rate, noise):
    """Samples of one note (its tail included) for an instrument."""
    tau = 2 * math.pi
    if inst in ("lead", "bass", "pad"):
        freq = midi_hz(pitch)
        atk = {"lead": .005, "bass": .004, "pad": .08}[inst]
        rel = {"lead": .08, "bass": .06, "pad": .25}[inst]
        n = max(1, int((seconds + rel) * rate))
        out = []
        for i in range(n):
            t = i / rate
            env = min(1., t / atk) * (1. if t <= seconds else math.exp(-(t - seconds) / (rel / 4)))
            if inst == "lead":
                ph = (t * freq) % 1.
                ph2 = (t * freq * 1.006) % 1.
                s = (ph - .5) * .6 + (ph2 - .5) * .6 + (.3 if ph < .5 else -.3) * .4
                env *= math.exp(-t * 1.2)
            elif inst == "bass":
                s = math.sin(tau * freq * t) + .35 * math.sin(tau * freq * 2 * t)
                env *= math.exp(-t * 1.5)
            else:
                s = (math.sin(tau * freq * t) + math.sin(tau * freq * 1.004 * t) + math.sin(tau * freq * .997 * t)) / 3.
            out.append(s * env * vel * .5)
        return out
    if inst == "kick":
        n = int(.32 * rate)
        out, phase = [], 0.
        for i in range(n):
            t = i / rate
            phase += tau * (45. + 95. * math.exp(-t * 28)) / rate
            out.append(math.sin(phase) * math.exp(-t * 11) * vel)
        return out
    if inst == "snare":
        n = int(.22 * rate)
        return [(noise.next() * .8 + math.sin(tau * 190 * i / rate) * .5) * math.exp(-i / rate * 20) * vel * .6 for i in range(n)]
    if inst == "hat":
        n = int(.07 * rate)
        out, prev = [], 0.
        for i in range(n):
            x = noise.next()
            out.append((x - prev) * .5 * math.exp(-i / rate * 70) * vel * .5)
            prev = x
        return out
    # clap: three short noise bursts and a tail
    n = int(.2 * rate)
    out = []
    for i in range(n):
        t = i / rate
        burst = max(math.exp(-((t - k * .012) % 1) * 90) if t >= k * .012 else 0. for k in range(3))
        out.append(noise.next() * (burst * .7 + math.exp(-t * 22) * .5) * vel * .5)
    return out


def duck_envelope(regions, count, rate, depth_db=-10., ramp=.15):
    """Per-sample gain: 1 outside, ``depth_db`` inside each region, linear ``ramp`` seconds down before it
    starts (so the music is fully down on the first word) and linear ``ramp`` seconds back up after it ends."""
    env = array("d", [1.]) * count
    low = 10 ** (depth_db / 20.)
    for start, end in regions:
        a, b = int((start - ramp) * rate), int(end * rate)
        s, e = int(start * rate), int(end * rate)
        r = max(1, int(ramp * rate))
        for i in range(max(0, a), min(count, e + r)):
            if i < s:
                g = 1. - (1. - low) * (i - a) / r
            elif i <= e:
                g = low
            else:
                g = low + (1. - low) * (i - e) / r
            if g < env[i]:
                env[i] = g
    return env


def apply_ducking(left, right, regions, rate, depth_db=-10., ramp=.15):
    """Duck the music buffers in place under voice regions (seconds); returns the envelope."""
    env = duck_envelope(regions, len(left), rate, depth_db, ramp)
    for start, end in regions:
        lo, hi = max(0, int((start - ramp) * rate) - 1), min(len(left), int((end + ramp) * rate) + 2)
        for i in range(lo, hi):
            g = env[i]
            left[i] *= g
            right[i] *= g
    return env


def render_buffers(score):
    """The mixed (left, right) float buffers of a score, ducked if the score has duck regions."""
    sc = normalize(score)
    rate, n = sc["sample_rate"], total_samples(sc)
    spb = beat_seconds(sc["bpm"])
    left, right = [0.] * n, [0.] * n
    noise = _Noise(sc["seed"])
    for track in sc["tracks"]:
        pan = (track["pan"] + 1.) * math.pi / 4
        gl, gr = math.cos(pan) * track["gain"], math.sin(pan) * track["gain"]
        for note in track["notes"]:
            start = int(round(note["beat"] * spb * rate))
            if start >= n:
                continue
            samples = voice(track["instrument"], note["pitch"], note["dur"] * spb, note["vel"], rate, noise)
            for k, s in enumerate(samples[:n - start]):
                left[start + k] += s * gl
                right[start + k] += s * gr
    if sc["duck"]:
        apply_ducking(left, right, sc["duck"], rate)
    return left, right


def pcm16(left, right):
    """Interleaved little-endian 16-bit stereo bytes, soft-clipped so a busy mix never wraps."""
    n = len(left)
    out = array("h", [0]) * (2 * n)
    out[0::2] = array("h", [int(math.tanh(x * .9) * 32000) for x in left])
    out[1::2] = array("h", [int(math.tanh(x * .9) * 32000) for x in right])
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes()


def wav_bytes(left, right, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm16(left, right))
    return buf.getvalue()


def render_wav(score):
    """Render a score to WAV bytes (stereo, 16-bit, ``sample_rate`` Hz, exactly bars*beats*60/bpm seconds)."""
    sc = normalize(score)
    left, right = render_buffers(sc)
    return wav_bytes(left, right, sc["sample_rate"])
