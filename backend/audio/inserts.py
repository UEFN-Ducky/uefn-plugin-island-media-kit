"""The sound effects of a clip, a track, a bus or the master, in the order they are stored:
{id, kind, on: false when bypassed, params: only those that differ from KINDS}. ui/mixer.js holds the same table
and plays the same formulas (its dynamics in ui/mixer-worklet.js follow ffmpeg's acompressor and agate)."""
from __future__ import annotations

import math

SR = 48000
MAX_INSERTS = 16
# kind: {param: (default, lowest, highest)}
KINDS = dict(
    eq=dict(low=(0, -24, 24), lowHz=(120, 20, 1000), mid=(0, -24, 24), midHz=(1000, 100, 10000), midQ=(1, .1, 10),
            high=(0, -24, 24), highHz=(8000, 1000, 18000)),
    highpass=dict(freq=(80, 20, 2000)),
    lowpass=dict(freq=(12000, 200, 20000)),
    denoise=dict(threshold=(-50, -80, -20), amount=(12, 0, 40)),
    gate=dict(threshold=(-45, -80, 0), ratio=(4, 1, 20), range=(-40, -60, 0), attack=(5, .1, 200), release=(150, 10, 2000)),
    comp=dict(threshold=(-20, -60, 0), ratio=(3, 1, 20), attack=(10, .1, 200), release=(150, 10, 2000), knee=(2.8, 1, 8), makeup=(0, 0, 24)),
    deess=dict(freq=(5500, 2000, 12000), threshold=(-30, -60, 0), ratio=(4, 1, 20), release=(60, 10, 500)),
    hum=dict(freq=(50, 40, 70), harmonics=(4, 1, 8), q=(30, 5, 60)),
    reverb=dict(time=(1.2, .2, 5), mix=(20, 0, 100)),
    delay=dict(time=(250, 20, 2000), feedback=(30, 0, 90), mix=(25, 0, 100)),
    limit=dict(ceiling=(-1, -24, 0), release=(50, 1, 1000)))
FLAT_Q = math.sqrt(.5)
# Noise removal: the sound is taken apart at these frequencies and each part closes by itself.
BANDS = (200, 800, 2500, 7000)
# Reverb, two rows of reflections after each other: (first ms, share of the time they fill, how many, seeds). The first differs left and right.
EARLY, LATE = (11., .25, 24, (17, 43)), (3., .6, 24, (71,))


def amp(db):
    return 10 ** (db / 20)


def checked(value):
    """The list of effects, corrected to what is stored; a wrong one is refused."""
    if not isinstance(value, list) or len(value) > MAX_INSERTS:
        raise ValueError("inserts must be a list of at most %d effects" % MAX_INSERTS)
    out, ids = [], set()
    for i, row in enumerate(value):
        if not isinstance(row, dict) or row.get("kind") not in KINDS:
            raise ValueError("An effect needs a kind: " + ", ".join(KINDS))
        if set(row) - {"id", "kind", "on", "params"}:
            raise ValueError("An effect has kind, on and params")
        table, given = KINDS[row["kind"]], row.get("params") or {}
        if not isinstance(given, dict) or set(given) - set(table):
            raise ValueError("%s has these params: %s" % (row["kind"], ", ".join(table)))
        params = {}
        for name, number in given.items():
            default, lo, hi = table[name]
            if isinstance(number, bool) or not isinstance(number, (int, float)) or not lo <= number <= hi:
                raise ValueError("%s %s goes from %s to %s" % (row["kind"], name, lo, hi))
            if number != default:
                params[name] = number
        ident = str(row.get("id") or "fx%d" % (i + 1))[:40]
        while ident in ids:
            ident += "b"
        ids.add(ident)
        out.append(dict(id=ident, kind=row["kind"], **({"on": False} if row.get("on") is False else {}), **({"params": params} if params else {})))
    return out


def params_of(row):
    return {k: (row.get("params") or {}).get(k, d[0]) for k, d in KINDS[row["kind"]].items()}


def taps(first, share, count, seed, seconds):
    """Reflections as [(ms, strength)], on whole samples: irregular, dying away by 60 dB over ``seconds``, together as loud as the sound itself."""
    out, x = [], seed
    for i in range(count):
        x = (x * 16807) % 2147483647
        ms = first + (seconds * 1000 * share - first) * (i + x / 2147483647) / count
        out.append((round(ms * 48) / 48, 10 ** (-3 * ms / 1000 / seconds)))
    loud = math.sqrt(sum(d * d for _, d in out))
    return [(ms, d / loud) for ms, d in out]


def _echo(rows, dry):
    # aecho cuts off at full scale even in float, so it works 36 dB down. It rounds a delay down: the 0.005 ms keep the sample.
    return "volume=0.015625:precision=float,aecho=%d:1:%s:%s,volume=64:precision=float" % (
        dry, "|".join("%.4f" % (ms + .005) for ms, _ in rows), "|".join("%.8g" % d for _, d in rows))


def filters(rows, ctx) -> list:
    """The ffmpeg filters of these effects for render/hooks.py ``chain``: text, or wire(graph, src, dst) for a branch."""
    out = []
    for row in rows or []:
        if row.get("kind") in KINDS and row.get("on") is not False:
            out += _one(row["kind"], params_of(row), ctx.num, ctx.label)
    return out


def _one(kind, p, n, label):
    if kind == "eq":
        return ["lowshelf=f=%s:t=s:w=1:g=%s" % (n(p["lowHz"]), n(p["low"])), "equalizer=f=%s:t=q:w=%s:g=%s" % (n(p["midHz"]), n(p["midQ"]), n(p["mid"])),
                "highshelf=f=%s:t=s:w=1:g=%s" % (n(p["highHz"]), n(p["high"]))]
    if kind in ("highpass", "lowpass"):
        return ["%s=f=%s:t=q:w=%s" % (kind, n(p["freq"]), n(FLAT_Q))]
    if kind == "hum":
        return ["bandreject=f=%s:t=q:w=%s" % (n(p["freq"] * i), n(p["q"])) for i in range(1, int(p["harmonics"]) + 1)]
    if kind == "gate":
        return ["agate=threshold=%s:ratio=%s:range=%s:attack=%s:release=%s" % tuple(n(v) for v in (amp(p["threshold"]), p["ratio"], amp(p["range"]), p["attack"], p["release"]))]
    if kind == "comp":
        return ["acompressor=threshold=%s:ratio=%s:attack=%s:release=%s:knee=%s:makeup=%s" % tuple(
            n(v) for v in (amp(p["threshold"]), p["ratio"], p["attack"], p["release"], p["knee"], amp(p["makeup"])))]
    if kind == "limit":
        return ["alimiter=limit=%s:attack=1:release=%s:level=disabled:latency=1" % (n(amp(p["ceiling"])), n(p["release"]))]
    if kind == "delay":
        rows, strength, i = [], p["mix"] / 100, 1
        while strength > .001 and i <= 64:
            rows.append((round(p["time"] * i), strength))
            strength, i = strength * p["feedback"] / 100, i + 1
        return [_echo(rows, 1)] if rows else []
    if kind == "deess":
        def deess(graph, src, dst):
            # What is above the frequency is taken out and put back quieter while it is too loud.
            dry, high, out, held = (label() for _ in range(4))
            graph.append("[%s]asplit=2[%s][%sa]" % (src, dry, high))
            graph.append("[%sa]highpass=f=%s:t=q:w=%s,asplit=2[%sb][%s]" % (high, n(p["freq"]), n(FLAT_Q), high, out))
            graph.append("[%sb]acompressor=threshold=%s:ratio=%s:attack=1:release=%s:knee=1:link=maximum:detection=peak[%s]" % (
                high, n(amp(p["threshold"])), n(p["ratio"]), n(p["release"]), held))
            graph.append("[%s]pan=stereo|c0=-1*c0|c1=-1*c1[%sc]" % (out, high))
            graph.append("[%s][%sc][%s]amix=inputs=3:normalize=0[%s]" % (dry, high, held, dst))
        return [deess]
    if kind == "denoise":
        def denoise(graph, src, dst):
            gate = "agate=threshold=%s:ratio=3:range=%s:attack=5:release=120" % (n(amp(p["threshold"])), n(amp(-p["amount"])))
            rest, parts = src, []
            for freq in BANDS:
                a, b, part, low, back = (label() for _ in range(5))
                graph.append("[%s]asplit=2[%s][%s]" % (rest, a, b))
                graph.append("[%s]lowpass=f=%s:t=q:w=%s,asplit=2[%s][%s]" % (a, n(freq), n(FLAT_Q), part, low))
                graph.append("[%s]pan=stereo|c0=-1*c0|c1=-1*c1[%s]" % (low, back))
                rest = label()
                graph.append("[%s][%s]amix=inputs=2:normalize=0[%s]" % (b, back, rest))
                parts.append(part)
            parts.append(rest)
            done = [label() for _ in parts]
            for part, end in zip(parts, done):
                graph.append("[%s]%s[%s]" % (part, gate, end))
            graph.append("".join("[%s]" % d for d in done) + "amix=inputs=%d:normalize=0[%s]" % (len(done), dst))
        return [denoise]

    def reverb(graph, src, dst):
        dry, wet, left, right, out = (label() for _ in range(5))
        early = [taps(*EARLY[:3], seed, p["time"]) for seed in EARLY[3]]
        graph.append("[%s]asplit=2[%s][%s]" % (src, dry, wet))
        graph.append("[%s]highpass=f=150:t=q:w=%s,lowpass=f=6000:t=q:w=%s,channelsplit=channel_layout=stereo[%sa][%sa]" % (wet, n(FLAT_Q), n(FLAT_Q), left, right))
        graph.append("[%sa]%s[%s]" % (left, _echo(early[0], 0), left))
        graph.append("[%sa]%s[%s]" % (right, _echo(early[1], 0), right))
        graph.append("[%s][%s]join=inputs=2:channel_layout=stereo,%s,volume=%s:precision=float[%s]" % (
            left, right, _echo(taps(*LATE[:3], LATE[3][0], p["time"]), 0), n(p["mix"] / 100), out))
        graph.append("[%s][%s]amix=inputs=2:normalize=0:duration=longest[%s]" % (dry, out, dst))
    return [reverb] if p["mix"] else []
