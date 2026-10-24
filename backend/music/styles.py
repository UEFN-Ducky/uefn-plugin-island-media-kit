"""Seeded score generators: a style, a tempo and a seed make the same score every time."""
from __future__ import annotations
import random

MINOR = (0, 2, 3, 5, 7, 8, 10)
MAJOR = (0, 2, 4, 5, 7, 9, 11)
# chord roots as scale degrees, one per bar, repeating
PROGRESSIONS = ((0, 5, 3, 4), (0, 3, 4, 4), (0, 2, 5, 4), (5, 3, 0, 4))

STYLES = {
    # name: (scale, root midi, kick beats, hat on offbeats, snare beats, lead density, pad gain, bass pattern)
    "edm": dict(scale=MINOR, root=45, kick=(0, 1, 2, 3), hat=True, snare=(1, 3), lead=.55, pad=.5, bass="offbeat"),
    "lofi": dict(scale=MINOR, root=43, kick=(0, 2.5), hat=True, snare=(1, 3), lead=.25, pad=.8, bass="root"),
    "chiptune": dict(scale=MAJOR, root=48, kick=(0, 2), hat=True, snare=(1, 3), lead=.8, pad=0., bass="walk"),
    "cinematic": dict(scale=MINOR, root=38, kick=(0,), hat=False, snare=(), lead=.15, pad=1., bass="root"),
}


def style_names():
    return sorted(STYLES)


def generate(style="edm", bpm=128, bars=16, seed=1, beats_per_bar=4):
    """A score in the given style. Raises ValueError for an unknown style."""
    spec = STYLES.get(str(style or "edm").lower())
    if spec is None:
        raise ValueError("Unknown style %r; use one of %s." % (style, ", ".join(style_names())))
    rng = random.Random(int(seed))
    prog = rng.choice(PROGRESSIONS)
    scale, root = spec["scale"], spec["root"]
    bpb = int(beats_per_bar)

    def degree(d, octave=0):
        return root + scale[d % 7] + 12 * (d // 7 + octave)

    kick, snare, hat, bass, pad, lead = [], [], [], [], [], []
    for bar in range(int(bars)):
        base, d = bar * bpb, prog[bar % len(prog)]
        for b in spec["kick"]:
            if b < bpb:
                kick.append(dict(beat=base + b, dur=.5, pitch=36, vel=.95))
        for b in spec["snare"]:
            if b < bpb:
                snare.append(dict(beat=base + b, dur=.5, pitch=38, vel=.8))
        if spec["hat"]:
            for step in range(bpb * 2):
                if step % 2 == 1:
                    hat.append(dict(beat=base + step / 2., dur=.25, pitch=42, vel=.5 + .2 * rng.random()))
        if spec["bass"] == "offbeat":
            for b in range(bpb):
                bass.append(dict(beat=base + b + .5, dur=.45, pitch=degree(d), vel=.85))
        elif spec["bass"] == "walk":
            for b in range(bpb * 2):
                bass.append(dict(beat=base + b / 2., dur=.45, pitch=degree(d + (0, 2, 4, 2)[b % 4]), vel=.8))
        else:
            bass.append(dict(beat=base, dur=bpb - .1, pitch=degree(d), vel=.85))
        if spec["pad"]:
            for third in (0, 2, 4):
                pad.append(dict(beat=base, dur=bpb, pitch=degree(d + third, 1), vel=.5 * spec["pad"]))
        at = 0
        while at < bpb * 2:
            if rng.random() < spec["lead"]:
                step = rng.choice((1, 1, 2, 3))
                lead.append(dict(beat=base + at / 2., dur=.45 * step, pitch=degree(d + rng.choice((0, 2, 4, 5, 7)), 2), vel=.55 + .25 * rng.random()))
                at += step
            else:
                at += 1
    tracks = [dict(instrument="kick", gain=.9, pan=0, notes=kick), dict(instrument="bass", gain=.8, pan=0, notes=bass)]
    if snare:
        tracks.append(dict(instrument="snare", gain=.6, pan=.1, notes=snare))
    if hat:
        tracks.append(dict(instrument="hat", gain=.5, pan=.3, notes=hat))
    if pad:
        tracks.append(dict(instrument="pad", gain=.55, pan=-.2, notes=pad))
    tracks.append(dict(instrument="lead", gain=.45, pan=.2, notes=lead))
    return dict(bpm=bpm, bars=bars, beats_per_bar=bpb, sample_rate=48000, seed=int(seed), tracks=tracks)
