"""Where a feature adds to the export without editing graph.py or export_audio.py. ui/ext.js has the same
stages for the preview, in the same order.

prepare(fn, order)        fn(request) -> the request as it is drawn and heard (clips over their cuts, a video in a video);
                          the same object when there is nothing to change. It can run twice. Lower order first.
layer(stage, fn, match)   stage "source": the clip's own pixels, before scaling (crop, keying)
                                "grade":  after exposure, contrast and saturation
                                "placed": the full output frame with the clip in place, effects drawn
    fn(clip, ctx) returns a list; each item is an ffmpeg filter ("hflip"), or wire(graph, src, dst) for a
    branch of its own: append clauses to graph that read [src] and end in [dst].
    last=True runs it after the other features of its stage.
size(fn, match)           fn(clip, w, h) -> (pixels wide, pixels high, area wide, area high): the "source" filters hand on a
    picture of that many pixels, showing an area that many times wider and higher than the clip's own picture, around
    the same middle. Fit, scale, rotation and position stay those of the clip's own picture.
overlay(fn)               fn(request, ctx) -> list like above, over the finished picture (captions)
audio(stage, fn, match)   "clip": fn(clip, ctx) -> filters after gain and fades; "master": fn(request, ctx) -> filters on the mix
timing(match, length, source, video, audio)   another clock for a clip:
    length(clip) seconds on the timeline; source(clip, p) source second at p; video(clip, ctx) -> filters that turn
    source PTS into clip time from 0; audio(clip, ctx) -> filters instead of atempo

ctx: w, h, fps, length, local (clip second at the layer's first frame), clock ("(T+…)" clip seconds in an
expression), origin, colors, media (the clip's row), held, num(value), label() a free label,
input(path, *options) -> "[n:v]" for a file of your own (a mask, a LUT picture)."""
from __future__ import annotations

LAYER = ("source", "grade", "placed")
AUDIO = ("clip", "master")
_layers = {stage: [] for stage in LAYER}
_audio = {stage: [] for stage in AUDIO}
_overlays, _clocks, _prepares, _sizes, _last = [], [], [], [], set()


def _add(rows, key, row):
    # Loading a plugin twice (an update, a test) replaces what it registered before.
    rows[:] = [r for r in rows if r[0] != key] + [(key, *row)]


def _key(fn):
    return (getattr(fn, "__module__", ""), getattr(fn, "__qualname__", repr(fn)))


def prepare(fn, order=50):
    _add(_prepares, _key(fn), (order, fn))


def prepared(request):
    for _, _, fn in sorted(_prepares, key=lambda row: row[1]):
        request = fn(request)
    return request


def layer(stage, fn, match=None, last=False):
    _add(_layers[stage], _key(fn), (match, fn))
    if last:
        _last.add(_key(fn))
    _layers[stage].sort(key=lambda row: row[0] in _last)


def size(fn, match=None):
    _add(_sizes, _key(fn), (match, fn))


def picture(clip, w, h):
    """The picture after the source stage: pixels wide and high, and how much more than the clip's own it shows."""
    for _, match, fn in _sizes:
        if match is None or match(clip):
            return fn(clip, w, h)
    return w, h, 1., 1.


def overlay(fn):
    _add(_overlays, _key(fn), (fn,))


def audio(stage, fn, match=None):
    _add(_audio[stage], _key(fn), (match, fn))


def timing(match, length, source, video=None, audio=None):
    _add(_clocks, _key(match), (match, dict(length=length, source=source, video=video, audio=audio)))


def clock_of(clip):
    for _, match, clock in _clocks:
        if match(clip):
            return clock
    return None


def clip_length(clip):
    clock = clock_of(clip)
    return float(clock["length"](clip)) if clock else (float(clip["out"]) - float(clip["in"])) / float(clip.get("speed") or 1)


def source_at(clip, p):
    clock = clock_of(clip)
    return float(clock["source"](clip, p)) if clock else float(clip["in"]) + p * float(clip.get("speed") or 1)


class Context:
    def __init__(self, **values):
        self._n = 0
        self.__dict__.update(values)

    def label(self):
        self._n += 1
        return "hk%s_%d" % (self.prefix, self._n)


def items(stage, clip, ctx):
    out = []
    for _, match, fn in _layers[stage]:
        if match is None or match(clip):
            out += list(fn(clip, ctx) or [])
    return out


def touched(clip):
    """True when any feature changes this clip's picture: it is then drawn per frame, not once."""
    return any(match is None or match(clip) for rows in _layers.values() for _, match, _ in rows)


def audio_items(stage, subject, ctx):
    out = []
    for _, match, fn in _audio[stage]:
        if match is None or match(subject):
            out += list(fn(subject, ctx) or [])
    return out


def overlay_items(request, ctx):
    return [item for _, fn in _overlays for item in (fn(request, ctx) or [])]


def chain(graph, src, steps, dst, label):
    """One line of filters from [src] to [dst]; a wire in between gets labels of its own."""
    run = []

    def flush(end):
        graph.append("[" + src + "]" + (",".join(run) or "null") + "[" + end + "]")
        run.clear()
    steps = list(steps)
    for i, step in enumerate(steps):
        if not callable(step):
            run.append(step)
            continue
        if run:
            end = label()
            flush(end)
            src = end
        end = dst if i == len(steps) - 1 else label()
        step(graph, src, end)
        src = end
    if run or not steps or src != dst:
        flush(dst)
