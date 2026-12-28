"""Music steps back while someone talks. Stored as sequence audio.duck:
{db, lead, hold, release: seconds, bus, speech: {media id: [[from, to] or [from, to, 0] when left out]}}, speech in
seconds of the source, so the dips follow every cut and move. A file without speech rows counts as talking throughout.
ui/mixer.js makes the same curve."""
from __future__ import annotations

import array
import math
import subprocess
import sys

from ..render import hooks

DEFAULTS = dict(db=8., lead=.08, hold=.2, release=.35)
LIMITS = dict(db=(0, 40), lead=(0, 2), hold=(0, 5), release=(.01, 5))
RATE, STEP = 16000, .02
MAX_ROWS = 6000


def checked(value, buses):
    if not isinstance(value, dict) or set(value) - set(DEFAULTS) - {"bus", "speech"}:
        raise ValueError("duck has db, lead, hold, release, bus and speech")
    out = {}
    for name, (lo, hi) in LIMITS.items():
        number = value.get(name, DEFAULTS[name])
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not lo <= number <= hi:
            raise ValueError("duck %s goes from %s to %s" % (name, lo, hi))
        out[name] = number
    bus = value.get("bus", "music")
    if bus not in buses or bus == "dialogue":
        raise ValueError("duck lowers the music, game or effects bus")
    if bus != "music":
        out["bus"] = bus
    speech = {}
    for media_id, rows in (value.get("speech") or {}).items():
        kept = []
        for row in rows:
            a, b = float(row[0]), float(row[1])
            if not 0 <= a < b < 1e6:
                raise ValueError("Speech rows go from a second to a later one")
            kept.append([round(a, 3), round(b, 3)] + ([0] if len(row) > 2 and not row[2] else []))
        speech[str(media_id)] = sorted(kept)
    if sum(map(len, speech.values())) > MAX_ROWS:
        raise ValueError("That is too much speech for one video")
    if speech:
        out["speech"] = speech
    return out


def _on_clip(clip, a, b):
    """Where source seconds a..b play on this clip, in clip seconds."""
    if hooks.clock_of(clip) is None:
        speed = float(clip.get("speed") or 1)
        return [((max(a, clip["in"]) - clip["in"]) / speed, (min(b, clip["out"]) - clip["in"]) / speed)]
    length, found, start = hooks.clip_length(clip), [], None
    steps = max(1, math.ceil(length / STEP))
    for i in range(steps + 1):
        p = length * i / steps
        inside = a <= hooks.source_at(clip, p) <= b
        if inside and start is None:
            start = p
        elif not inside and start is not None:
            found.append((start, p))
            start = None
    return found + ([(start, length)] if start is not None else [])


def spoken(clips, duck):
    """[[from, to]] on the timeline where these clips talk; what is closer together than one dip is one stretch."""
    rows = []
    for c in clips:
        for row in (duck.get("speech") or {}).get(c.get("mediaId")) or [[c["in"], c["out"]]]:
            if len(row) > 2 and not row[2] or row[1] <= c["in"] or row[0] >= c["out"]:
                continue
            rows += [[c["start"] + p, c["start"] + q] for p, q in _on_clip(c, row[0], row[1]) if q > p]
    rows.sort()
    out, near = [], duck["lead"] + duck["hold"] + duck["release"]
    for a, b in rows:
        if out and a - out[-1][1] <= near:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def curve(clips, duck):
    """The dip as [(second, dB)], straight lines between; empty when nobody talks."""
    d, out = {**DEFAULTS, **duck}, []
    for a, b in spoken(clips, d):
        out += [(a - d["lead"], 0.), (a, -d["db"]), (b + d["hold"], -d["db"]), (b + d["hold"] + d["release"], 0.)]
    return out


def talking(levels, step=STEP):
    """[[from, to]] of the stretches in levels (dB per step) that stand out from the background."""
    heard = sorted(v for v in levels if v > -80)
    if not heard:
        return []
    floor, top = heard[len(heard) // 10], heard[int(len(heard) * .95)]
    line = max(-55., top - 30, min(floor + 10, top - 8))
    rows = []
    for i, v in enumerate(levels):
        if v < line:
            continue
        if rows and i * step - rows[-1][1] <= .25:
            rows[-1][1] = (i + 1) * step
        else:
            rows.append([i * step, (i + 1) * step])
    return [[round(a, 3), round(b, 3)] for a, b in rows if b - a >= .08]


def listen(ffmpeg, path, hidden=0):
    """Where someone talks in a file, from the level of its voice range. It does not tell a voice from music."""
    done = subprocess.run([str(ffmpeg), "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-vn", "-af",
                           "aresample=%d:async=1:first_pts=0,aformat=sample_fmts=flt:channel_layouts=mono,highpass=f=120,lowpass=f=4500" % RATE,
                           "-f", "f32le", "-"], capture_output=True, timeout=900, creationflags=hidden)
    if done.returncode or not done.stdout:
        raise ValueError("The sound of this file could not be read.")
    values = array.array("f", done.stdout[:len(done.stdout) // 4 * 4])
    if sys.byteorder == "big":
        values.byteswap()
    size = int(RATE * STEP)
    levels = []
    for i in range(0, len(values), size):
        part = values[i:i + size]
        power = sum(v * v for v in part) / len(part)
        levels.append(10 * math.log10(power) if power > 1e-12 else -120.)
    return talking(levels)
