"""Sound-effect presets: short one-shot sounds made from maths, with no sample files."""
from __future__ import annotations
import math

from .score import SAMPLE_RATE, _Noise, wav_bytes

TAU = 2 * math.pi


def _sweep(seconds, f0, f1, decay, rate, wave="sine"):
    n, phase, out = int(seconds * rate), 0., []
    for i in range(n):
        t = i / rate
        phase += TAU * (f0 + (f1 - f0) * (t / seconds)) / rate
        s = math.sin(phase) if wave == "sine" else (1. if math.sin(phase) >= 0 else -1.) * .5
        out.append(s * math.exp(-t * decay))
    return out


def _noise(seconds, decay, rate, shape=None):
    nz, n = _Noise(7), int(seconds * rate)
    return [nz.next() * math.exp(-i / rate * decay) * (shape(i / n) if shape else 1.) for i in range(n)]


def _mix(*parts):
    n = max(len(p) for p in parts)
    return [sum(p[i] if i < len(p) else 0. for p in parts) for i in range(n)]


def _tones(freqs, step, each, decay, rate):
    out = [0.] * (int((len(freqs) - 1) * step * rate) + int(each * rate))
    for k, f in enumerate(freqs):
        start = int(k * step * rate)
        for i, s in enumerate(_sweep(each, f, f, decay, rate)):
            out[start + i] += s
    return out


PRESETS = {
    "click": lambda r: _mix(_sweep(.04, 2400, 1800, 90, r), _noise(.01, 300, r)),
    "pop": lambda r: _sweep(.12, 900, 200, 30, r),
    "whoosh": lambda r: _noise(.6, 0., r, lambda x: math.sin(math.pi * x) ** 2 * .8),
    "swoosh_down": lambda r: _mix(_sweep(.5, 1200, 150, 4, r), _noise(.5, 4, r, lambda x: .3)),
    "riser": lambda r: _mix(_sweep(2., 200, 1600, 0., r), _noise(2., 0., r, lambda x: x * .35)),
    "impact": lambda r: _mix(_sweep(.9, 80, 35, 5, r), _noise(.25, 14, r)),
    "hit": lambda r: _mix(_sweep(.18, 220, 90, 18, r), _noise(.08, 40, r)),
    "laser": lambda r: _sweep(.35, 2400, 300, 6, r, "square"),
    "coin": lambda r: _tones([988, 1319], .07, .35, 7, r),
    "success": lambda r: _tones([523, 659, 784, 1047], .09, .5, 5, r),
    "error": lambda r: _mix(_sweep(.35, 150, 140, 3, r, "square"), _sweep(.35, 157, 147, 3, r, "square")),
    "explosion": lambda r: _mix(_noise(1.4, 3.2, r), _sweep(1., 90, 28, 4, r)),
}


def preset_names():
    return sorted(PRESETS)


def render_sfx(name, rate=SAMPLE_RATE, gain=.8):
    """Mono samples (floats within +/-1) of a preset. Raises ValueError for an unknown name."""
    make = PRESETS.get(str(name or "").lower())
    if make is None:
        raise ValueError("Unknown sound effect %r; use one of %s." % (name, ", ".join(preset_names())))
    samples = make(rate)
    peak = max((abs(s) for s in samples), default=0.) or 1.
    scale = min(1., float(gain)) / peak
    return [s * scale for s in samples]


def sfx_wav(name, rate=SAMPLE_RATE, gain=.8):
    samples = render_sfx(name, rate, gain)
    return wav_bytes(samples, samples, rate)
