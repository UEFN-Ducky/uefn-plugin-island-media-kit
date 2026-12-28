"""An export made of parts of about five seconds that are kept: after a change, a failure or a cancel only what is
missing is drawn again. The parts hold the picture only; they are joined without a second encode and get the
sound of the whole video in one piece.

A part must show exactly what the whole video shows, so ``cuts`` only divides where that is certain: not in a
transition or fade, not in a clip whose filters remember earlier frames, and only at times that FFmpeg's clock of
whole microseconds holds exactly. Where nothing is certain the video is made in one go, as before.

A part is named by the commands that draw it (``commands``) and the content of its files, so any change that would
be seen gives another name, whichever feature made it."""
from __future__ import annotations

from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

from . import hooks
from .graph import PAST_STEP, SEEK_MARGIN, STATIC_STILL_EFFECTS, compile_graph, compile_sound, num
from .graph_file import graph_arguments, managed_graph
from .runtime import _NO_WINDOW
from .spec import CLIP_DEFAULTS

VERSION = 1
SECONDS, SPREAD, SHORTEST = 5, 2, 15
RATED_SECONDS = 20      # with a chosen bitrate: encoders overshoot it at the start of every file
CORES = str(max(2, min(16, os.cpu_count() or 2)))
LIMIT = 5 * 1024 ** 3
AGAIN = (2, 5)          # seconds before another try
MICRO = 1000000
# Filters that draw a frame from that frame alone.
SAFE = frozenset("""trim setpts settb fps scale format lutrgb lut lutyuv lut3d colorchannelmixer split overlay null crop pad rotate shear
    hflip vflip transpose color geq loop alphaextract alphamerge blend maskedmerge gblur avgblur boxblur unsharp pixelize eq hue curves
    vignette chromakey colorkey despill extractplanes mergeplanes premultiply unpremultiply colorbalance colorlevels exposure
    colortemperature monochrome colorize rgbashift chromashift remap lenscorrection negate setsar hstack vstack""".split())
# Settings a clip may have and still look the same however it is entered.
PLAIN = frozenset({*CLIP_DEFAULTS, "id", "mediaId", "track", "start", "in", "out", "kind", "group", "link", "takes", "take", "text", "font", "weight",
    "size", "color", "outline", "outlineColor", "bg", "align", "ty", "glow", "gradient", "tracking", "leading", "shadows", "gainDb", "pan",
    "inserts", "fadeInCurve", "fadeOutCurve", "transAlign", "transDir", "transEase", "transSoft", "transAudio", "_real", "_exit", "_xin", "_xout"})


class OneGo(Exception):
    """This video can't be divided safely."""


# ---------- the commands of a compiled picture ----------
def pieces(text, mark):
    """Split at ``mark`` outside quotes, brackets and escapes."""
    out, start, quoted, deep, n = [], 0, False, 0, 0
    while n < len(text):
        ch = text[n]
        if ch == "\\":
            n += 1
        elif ch == "'":
            quoted = not quoted
        elif not quoted:
            if ch == "(":
                deep += 1
            elif ch == ")":
                deep -= 1
            elif ch == mark and deep <= 0:
                out.append(text[start:n])
                start = n + 1
        n += 1
    return out + [text[start:]]


_CLAUSE = re.compile(r"^((?:\[[^\[\]]+\])*)(.*?)((?:\[[^\[\]]+\])*)$", re.S)
_FILE = re.compile(r"(\d+):v(?::0)?")


def _labels(text):
    return re.findall(r"\[([^\[\]]+)\]", text)


def commands(plan):
    """({input number: its arguments}, [(labels in, filters, labels out)]) of the picture alone, without what only the
    sound or clips outside the range need."""
    groups, one = [], []
    for n, word in enumerate(plan["input_arguments"][1:], 1):
        one.append(str(word))
        if plan["input_arguments"][n - 1] == "-i":
            groups.append(one)
            one = []
    if plan["input_arguments"][0] != "-copyts" or one:
        raise OneGo("unknown input arguments")
    clauses = [tuple(_CLAUSE.match(c).groups()) for c in pieces(plan["filter_complex"], ";")]
    clauses = [(_labels(a), body, _labels(b)) for a, body, b in clauses]
    made = {label: n for n, (_, _, outs) in enumerate(clauses) for label in outs}
    used, todo, taken = set(), ["vout"], {"vout"}
    while todo:
        label = todo.pop()
        if _FILE.fullmatch(label):
            continue
        if label not in made:
            raise OneGo("unknown stream " + label)
        if made[label] not in used:
            used.add(made[label])
            todo += clauses[made[label]][0]
            taken |= set(clauses[made[label]][0])
    kept = [clauses[n] for n in sorted(used)]
    if any(set(outs) - taken for _, _, outs in kept):
        raise OneGo("a stream is left over")
    files = {int(_FILE.fullmatch(i).group(1)) for ins, _, _ in kept for i in ins if _FILE.fullmatch(i)}
    return {n: groups[n] for n in files}, kept


def filters_of(clauses):
    """The names of the filters, "?" for one whose drawing depends on chance or on counting frames."""
    names = set()
    for _, body, _ in clauses:
        for step in pieces(body, ","):
            name = step.split("=", 1)[0].split("@")[0].strip()
            if name == "sendcmd" and step.startswith("sendcmd=c='0-1000000 [expr] ") and "random(" not in step:
                continue        # sets a filter from the clock before every frame
            names.add("?" if name in ("geq", "blend", "lut", "lutrgb", "rotate", "overlay", "scale", "crop") and re.search(r"random\(|\b[Nn]\b", step.split("=", 1)[-1]) else name)
    return names


def written(files, clauses):
    """(arguments, filter text) with inputs and streams numbered in the order they are used."""
    order, names = {}, {"vout": "vout"}

    def name(label):
        found = _FILE.fullmatch(label)
        if found:
            return "%d:v:0" % order.setdefault(int(found.group(1)), len(order))
        return names.setdefault(label, "p%d" % len(names))
    text = ";".join("".join("[%s]" % name(i) for i in ins) + body + "".join("[%s]" % name(o) for o in outs) for ins, body, outs in clauses)
    return ["-copyts", *(w for n in sorted(order, key=order.get) for w in files[n])], text


# ---------- where to divide ----------
def whole_clips(request):
    return [{**CLIP_DEFAULTS, **c} for c in request["sequence"]["clips"]]


class Cutter:
    """Finds the cuts of a prepared request. ``zero(media id)``: whether the picture of a file starts at time 0."""

    def __init__(self, request, zero=lambda mid: True):
        self.request, self.zero = request, zero
        self.fps = Fraction(str(request["output"]["fps"]))
        self.first = Fraction(str(request["range"]["start"]))
        self.count = math.ceil(Fraction(str(request["range"]["duration"])) * self.fps)
        self.media = {m["id"]: m for m in request["media"]}
        lanes = {l["id"] for l in request["sequence"].get("lanes") or [] if not l.get("hide")}
        self.clips = [c for c in whole_clips(request) if c["track"] in lanes and
                      (c.get("kind") == "text" or (self.media.get(c.get("mediaId")) or {}).get("kind") in ("video", "image"))]
        self.captions = any(t.get("show") is True for t in (request["sequence"].get("captions") or {}).get("tracks") or [])
        self.memory = {}
        self.seconds = RATED_SECONDS if request["output"]["container"] == "mp4" and request["output"].get("video_bitrate") else SECONDS
        self.lead = next(n for n in range(1, 10 ** 6) if self.exact(n / self.fps))

    def time(self, n):
        return float(self.first + n / self.fps)

    def end(self, c):
        return float(c["start"]) + hooks.clip_length(c)

    def exact(self, seconds):
        return (seconds * MICRO).denominator == 1

    def passed(self, c, n):
        """(frames from the clip's start to frame n, whether that is a whole number)."""
        frames = (self.first + n / self.fps - Fraction(str(c["start"]))) * self.fps
        return frames, abs(frames - round(frames)) < Fraction(1, 10 ** 5) + self.fps / MICRO

    def running(self, n):
        at = self.time(n)
        return [c for c in self.clips if float(c["start"]) < at < self.end(c) - 1e-9]

    def between(self, n):
        """Whether a clip that started between two frames runs through frame n."""
        return any(not self.passed(c, n)[1] for c in self.running(n))

    def origin(self, n):
        """The frame where the drawing of a part that starts at frame n begins: a little earlier when a clip that started
        between two frames runs through n, so that it can start between two frames again."""
        return n - self.lead if n and self.between(n) else n

    def grid(self, n, until):
        """Whether clips that start or end up to frame ``until`` fall on the same frames counted from frame n."""
        whole, part, last = float(self.first), self.time(n), self.time(until)
        def frame(x, origin):
            return math.ceil(Fraction(str(x - origin)) * self.fps)
        return all(frame(x, whole) == n + frame(x, part) for c in self.clips for x in (float(c["start"]), self.end(c)) if part < x < last)

    def forgetful(self, c):
        """Whether every filter of this clip draws a frame from that frame alone."""
        if c["id"] not in self.memory:
            at = max(float(self.first), float(c["start"]))
            alone = dict(self.request, range=dict(start=at, end=at + .2, duration=.2), sequence=dict(self.request["sequence"], clips=[self.entered(c)], captions=None))
            try:
                plan = compile_graph(dict(alone, whole=self.request), {m: "file" for m in self.media}, defer_text_resources=True, sound=False)
                self.memory[c["id"]] = filters_of(commands(plan)[1]) <= SAFE
            except Exception:
                self.memory[c["id"]] = False
        return self.memory[c["id"]]

    def plain(self, c):
        return (set(k for k, v in c.items() if v not in (None, "", [], {}, False)) <= PLAIN and not c.get("anim") and c["effect"] in STATIC_STILL_EFFECTS
                and not hooks.touched(c))

    @staticmethod
    def entered(c):
        """The clip after its way in: a finished fade or transition changes nothing any more."""
        return {**c, "fadeIn": 0, "trans": "none"} if c.get("fadeIn") or c.get("trans", "none") != "none" else c

    def lands(self, c, begins, k):
        """Whether the footage falls on the same frames when the clip is entered at source second ``begins``, k frames in.
        The export's clock counts whole microseconds from the clip's first second, rounded down, and a picture goes to the
        next frame: one microsecond can decide. A file's own times are rounded too, so each is tried a little beside."""
        first, here, speed = float(num(c["in"])) / 1e-6, float(num(begins)) / 1e-6, float(c["speed"])
        if speed == 1 and self.exact(k / self.fps) and here - first == int(k / self.fps * MICRO):
            return True
        try:
            own = Fraction(str(self.media[c["mediaId"]].get("fps")))
        except (ValueError, ZeroDivisionError):
            return False
        if not own > 0:
            return False
        up, down = self.fps.numerator, self.fps.denominator * MICRO
        at = math.floor(Fraction(here) * own / MICRO)
        for frame in range(at, at + 600):
            for time_ in (round(frame * MICRO / own) + d for d in (-1, 0, 1)):
                whole, part = -(-int((time_ - first) / speed) * up // down), -(-int((time_ - here) / speed) * up // down)
                if max(0, whole - k) != max(0, part):
                    return False
        return True

    def across(self, c, n):
        """The clip as a part that starts at frame n plays it, or None when it can't start inside this clip."""
        start, end, at, frame = float(c["start"]), self.end(c), self.time(n), float(1 / self.fps)
        way_in = max(float(c.get("fadeIn") or 0), float(c.get("transDur") or 0) if c.get("trans", "none") != "none" else 0)
        way_out = max(float(c.get("fadeOut") or 0), float(c.get("transOutDur") or 0) if c.get("transOut", "none") not in ("none", "exit") else 0)
        if way_in and at < start + way_in + 3 * frame or way_out and at > end - way_out - 2 * frame:
            return None
        if c.get("_exit") and at > start + float(c["_exit"]["at"]) - 2 * frame:
            return None
        if hooks.clock_of(c):
            return None
        new, still = self.entered(c), c.get("kind") == "text" or self.media[c["mediaId"]]["kind"] == "image"
        passed, steady = self.passed(c, n)
        k, speed = round(passed), float(c["speed"])
        if still and steady:
            return new if self.plain(c) or self.forgetful(c) else None
        if steady:
            begins = float(c["in"]) + (at - start) * speed
            if not self.forgetful(c):
                return None
        else:
            # It starts between two frames and the export puts it on the one before (setpts drops the fraction), but ends
            # it at its real time. The part gets a clip that starts as far between frame n and the next, with the footage
            # shown at n. Words, held pictures and a way out count from the real clip: not with those.
            begun = (Fraction(str(c["start"])) - self.first) * self.fps
            k = n - math.floor(begun + PAST_STEP * self.fps)
            follower = any(o["track"] == c["track"] and o["id"] != c["id"] and o.get("trans", "none") != "none" and abs(float(o["start"]) - end) < .05 for o in self.clips)
            if self.captions or follower or way_out or c.get("_exit") or not self.plain(c):
                return None
            begins = float(Fraction(str(c["in"])) + Fraction(str(c["speed"])) * k / self.fps)
            new = {**new, "start": float(self.first + (n + begun - math.floor(begun)) / self.fps), "in": begins}
            if begins >= float(c["out"]) - speed * frame:
                return None
            if still:
                return new
        if not self.lands(c, begins, k):
            return None
        # A clip read from its beginning is counted from the file's first picture; one read from further on is not.
        if (float(c["in"]) <= SEEK_MARGIN < begins and not self.zero(c["mediaId"])):
            return None
        return new

    def ok(self, n):
        if not self.exact(self.first + n / self.fps):
            return False
        begin, running = self.origin(n), self.running(n)
        if not self.grid(begin, min(self.count, n + self.frames(3 * self.seconds))) or any(self.across(c, n) is None for c in running):
            return False
        # FFmpeg takes no fade that began before the drawing does, not even of a clip that ends before frame n.
        if any(float(c.get("fadeOut") or 0) or c.get("transOut", "none") != "none" or c.get("_exit") for c in self.running(begin) if c not in running):
            return False
        return begin == n or all(self.across(c, begin) is not None for c in running if float(c["start"]) < self.time(begin))

    def frames(self, seconds):
        return int(seconds * self.fps)

    def cuts(self):
        """The first frame of every part."""
        out = [0]
        if self.count < self.frames(SHORTEST):
            return out
        while self.count - out[-1] > self.frames(self.seconds + SPREAD):
            goal, spread = out[-1] + self.frames(self.seconds), self.frames(SPREAD)
            near = sorted(range(goal - spread, goal + spread + 1), key=lambda n: abs(n - goal))
            found = next((n for n in (*near, *range(goal + spread + 1, self.count - self.frames(1))) if n < self.count and self.ok(n)), None)
            if found is None:
                break
            out.append(found)
        ends = out[1:] + [self.count]
        if any(not self.grid(self.origin(a), b) for a, b in zip(out, ends)):
            raise OneGo("the clips do not fall on whole frames")
        return out

    def part(self, first, until):
        """(request for frames first..until, {clip id: source second its reading may start at}, frames to drop before the first)."""
        begin = self.origin(first)
        # A clip that runs on behind the part must not end in it: a picture that started between two frames would miss its last one.
        behind = min(self.count, until + self.lead) if until < self.count and self.between(until) else until
        at, stop, real, last = self.time(begin), self.time(behind), self.time(first), self.time(until)
        length = float((behind - begin) / self.fps)
        while math.ceil(Fraction(str(length)) * self.fps) > behind - begin:
            length -= 1e-9
        shown, reads, clips = {c["id"] for c in self.clips}, {}, []
        for c in whole_clips(self.request):
            start, end = float(c["start"]), self.end(c)
            if c.get("kind") == "text" and (end <= real or start >= last) or behind > until and start >= last:
                continue
            if c["id"] in shown and first and start < at < end - 1e-9:
                c = self.across(c, begin) if real < end - 1e-9 else self.entered(c)
            clips.append(c)
            if c["id"] in shown and c.get("kind") != "text" and self.media[c["mediaId"]]["kind"] == "video" and not hooks.clock_of(c):
                inside, start = start < stop and end > at, float(c["start"])
                reads[c["id"]] = float(c["in"]) + max(0, at - float(c["start"])) * float(c["speed"]) if inside else max(float(c["in"]), float(c["out"]) - 1)
        request = dict(self.request, whole=self.request, range=dict(start=at, end=at + length, duration=length), sequence=dict(self.request["sequence"], clips=clips))
        context = self.request.get("render_context")
        if context:
            texts = {c["id"] for c in clips if c.get("kind") == "text"}
            request["render_context"] = dict(context, text_metrics=[m for m in context.get("text_metrics") or [] if m["clip_id"] in texts])
        return request, reads, first - begin

    @staticmethod
    def only(clauses, skip, count):
        """The commands with just the part's own frames at the end."""
        ins, body, outs = clauses[-1]
        if outs != ["vout"] or not body.startswith("trim=end_frame="):
            raise OneGo("unknown end of the picture")
        rest = body.split(",", 1)[1]
        return [*clauses[:-1], (ins, "trim=start_frame=%d:end_frame=%d,%s" % (skip, skip + count, rest), outs)]

    def closer(self, request, reads, paths, files, clauses):
        """Read each file from just before the first picture the part needs, not from the clip's beginning."""
        needs = {}
        for c in request["sequence"]["clips"]:
            if c["id"] in reads:
                offset = max(0., float(c["in"]) - SEEK_MARGIN)
                sign = (str(paths[c["mediaId"]]), num(offset) if offset > 0 else "", num(float(c["out"]) + SEEK_MARGIN - offset))
                needs[sign] = (min(needs.get(sign, (1e18,))[0], reads[c["id"]]), float(c["out"]), c["mediaId"])
        clauses = list(clauses)
        for n, words in files.items():
            seek = words[words.index("-ss") + 1] if "-ss" in words else ""
            need = needs.get((words[-1], seek, words[words.index("-t") + 1])) if "-t" in words else None
            if need is None or need[0] - SEEK_MARGIN <= float(seek or 0) + 1:
                continue
            begin = need[0] - SEEK_MARGIN
            if not seek:
                if not self.zero(need[2]):
                    continue
                # Its times are no longer counted from the first picture that is read.
                streams = {o for ins, _, outs in clauses for i in ins if (_FILE.fullmatch(i) or [0, None])[1] == str(n) for o in outs}
                users = [k for k, (ins, _, _) in enumerate(clauses) if streams & set(ins)]
                rebased = "setpts=PTS-STARTPTS,"
                if not users or not all(clauses[k][1].startswith(rebased + "trim=end=") for k in users):
                    continue
                for k in users:
                    clauses[k] = (clauses[k][0], clauses[k][1][len(rebased):], clauses[k][2])
            rest = words[words.index("-t"):]
            files[n] = [*words[:words.index("-ss") if seek else words.index("-t")], "-ss", num(begin), "-t", num(need[1] + SEEK_MARGIN - begin), *rest[2:]]
        return files, clauses


# ---------- names ----------
_SEEN = {}


def content(path):
    """What a file holds; a numbered row of pictures is known by its folder."""
    path = Path(path)
    if not path.is_file():
        return path.parent.name + "/" + path.name
    seen = path.stat()
    key = (str(path), seen.st_size, seen.st_mtime_ns)
    if key not in _SEEN:
        whole = hashlib.sha256()
        with path.open("rb") as stream:
            for raw in iter(lambda: stream.read(1 << 20), b""):
                whole.update(raw)
        if len(_SEEN) > 2000:
            _SEEN.clear()
        _SEEN[key] = whole.hexdigest()
    return path.parent.name + "/" + _SEEN[key]


def name_of(request, paths, files, clauses, video_args, tools):
    """The name of a part: a hash of everything that decides its pixels."""
    from ..edit.export_canvas import LAYER_VERSION
    media = {m["id"]: m for m in request["media"]}
    sources = {str(p): "source " + str(media[mid].get("sha256")) for mid, p in paths.items() if mid in media}
    arguments, text = written(files, clauses)
    arguments = [sources.get(w) or ("title" if w == "deferred-text-input" else content(w)) if n and arguments[n - 1] == "-i" else w for n, w in enumerate(arguments)]
    at, titles, context = float(request["range"]["start"]), [], request.get("render_context") or {}
    for c in request["sequence"]["clips"]:
        if c.get("kind") == "text":
            titles.append([{k: v for k, v in c.items() if k not in ("id", "start", "track", "group", "link")}, round(float(c["start"]) - at, 6),
                           [m.get("lines") for m in context.get("text_metrics") or [] if m["clip_id"] == c["id"]],
                           [f for f in context.get("fonts") or [] if f.get("family") == (c.get("font") or "Geist")]])
    if titles:
        titles.append([context.get("colors"), LAYER_VERSION])
    told = [VERSION, arguments, text, titles, request["output"], request["range"]["duration"], list(video_args), tools]
    return hashlib.sha256(json.dumps(told, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:40]


# ---------- running FFmpeg ----------
def run(argv, check, tell=lambda micro: None, stop=None):
    """One FFmpeg, watched. Returns (exit code, the end of what it said); it never outlives an exception."""
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    said, at = bytearray(), [0]

    def progress():
        for line in proc.stdout:
            key, _, value = line.decode("ascii", "replace").strip().partition("=")
            if key == "out_time_us" and value.lstrip("-").isdigit():
                at[0] = max(0, int(value))

    def errors():
        for raw in iter(lambda: proc.stderr.read(4096), b""):
            said.extend(raw)
            del said[:-65536]
    readers = [threading.Thread(target=f, daemon=True) for f in (progress, errors)]
    try:
        for r in readers:
            r.start()
        moved, last = time.monotonic(), 0
        while proc.poll() is None:
            check()
            tell(at[0])
            if at[0] != last:
                moved, last = time.monotonic(), at[0]
            if time.monotonic() - moved > 900:
                raise TimeoutError("FFmpeg stands still")
            (stop or threading.Event()).wait(.1)
        for r in readers:
            r.join(5)
        return proc.returncode, bytes(said)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(10)
        for stream in (proc.stdout, proc.stderr):
            stream.close()


def probe(ffprobe, path, *asked):
    done = subprocess.run([str(ffprobe), "-v", "error", "-select_streams", "v:0", *asked, "-of", "json", str(path)], stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=600, creationflags=_NO_WINDOW)
    return json.loads(done.stdout or b"{}") if done.returncode == 0 else {}


def starts_at_zero(ffprobe, path):
    rows = probe(ffprobe, path, "-show_entries", "stream=start_time").get("streams") or [{}]
    return float(rows[0].get("start_time") or 1) == 0


def in_order(ffprobe, path, count, fps):
    """Whether a file holds exactly ``count`` pictures, each at its time."""
    times = sorted(float(p["pts_time"]) for p in probe(ffprobe, path, "-show_entries", "packet=pts_time").get("packets") or [] if "pts_time" in p)
    return len(times) == count and all(abs(t - times[0] - float(n / fps)) < .45 / float(fps) for n, t in enumerate(times)) and abs(times[0]) < .45 / float(fps)


# ---------- the store ----------
def prune(folder, keep=(), limit=None):
    """Delete the parts used longest ago until the rest fits; leftovers of a stopped part go after a day."""
    rows, now = [], time.time()
    for path in Path(folder).iterdir():
        try:
            seen = path.stat()
            if ".making" in path.name or path.suffix == ".txt":
                if now - seen.st_mtime > 86400:
                    path.unlink()
            elif path.is_file():
                rows.append((seen.st_mtime, seen.st_size, path))
        except OSError:
            continue
    total = sum(r[1] for r in rows)
    for _, size, path in sorted(rows, key=lambda r: r[0]):
        if total <= (LIMIT if limit is None else limit):
            break
        if path.name not in keep:
            try:
                path.unlink()
                total -= size
            except OSError:
                pass


def room(folder, request, count):
    """Whether the disk holds the parts beside the finished file."""
    out = request["output"]
    each = {"mov": .5, "mp4": .05}.get(out["container"], .3 if out.get("lossless") else .06) * int(out["width"]) * int(out["height"])
    return shutil.disk_usage(folder).free > 2.2 * each * count + 2 * 1024 ** 3


# ---------- making the video ----------
def make(request, paths, folder, tools, codecs, output, text, check, tell=lambda share: None, stop=None, say=lambda why: None):
    """Write ``output`` from kept and new parts. Returns dict(encoder, parts, reused, observations, attempts), or None when
    the video has to be made in one go. codecs: [(encoder, its arguments)], tried in this order. text(request) gives the
    drawn titles of a part. InterruptedError from ``check`` goes through; parts that are done stay. say(why) hears why not."""
    ffmpeg, ffprobe = (str(t) for t in tools)
    store = Path(folder) / "parts"
    container = request["output"]["container"]
    zero = {}

    def starts(mid):
        if mid not in zero:
            zero[mid] = starts_at_zero(ffprobe, paths[mid])
        return zero[mid]
    try:
        request = hooks.prepared(request)
        cutter = Cutter(request, starts)
        begins = cutter.cuts()
        if len(begins) < 2:
            say("no safe place to divide" if cutter.count >= cutter.frames(SHORTEST) else "short")
            return None
        store.mkdir(parents=True, exist_ok=True)
        if not room(store, request, cutter.count):
            say("not enough room on the disk")
            return None
        seen = os.stat(ffmpeg)
        rows = []
        for a, b in zip(begins, begins[1:] + [cutter.count]):
            check()
            part, reads, skip = cutter.part(a, b)
            files, clauses = cutter.closer(part, reads, paths, *commands(compile_graph(part, paths, defer_text_resources=True, sound=False)))
            rows.append(dict(request=part, reads=reads, files=files, clauses=cutter.only(clauses, skip, b - a), frames=b - a, skip=skip))
    except InterruptedError:
        raise
    except Exception as exc:
        say("%s: %s" % (type(exc).__name__, exc))
        return None
    attempts = []
    for encoder, arguments in codecs:
        if "-c:a" not in arguments:
            return None
        split = arguments.index("-c:a")
        video, rest = arguments[:split], arguments[split:]
        try:
            made = _parts(rows, paths, store, ffmpeg, container, video, [seen.st_size, seen.st_mtime_ns], text, check, tell, stop, cutter)
            if isinstance(made, dict):
                attempts.append(dict(made, encoder=encoder, ok=False))
                say("the encoder " + encoder + " failed")
                continue
            names, reused, observations = made
            if not _join(request, paths, store, names, rows, cutter, ffmpeg, ffprobe, container, rest, output, check, stop):
                # Something about these files is wrong: they are not used again.
                for name in names:
                    (store / name).unlink(missing_ok=True)
                say("the joined file is not right")
                return None
            prune(store)
            return dict(encoder=encoder, parts=len(rows), reused=reused, observations=observations, attempts=[*attempts, dict(encoder=encoder, ok=True)])
        except InterruptedError:
            raise
        except Exception as exc:
            Path(output).unlink(missing_ok=True)
            say("%s: %s" % (type(exc).__name__, exc))
            return None
    return None


def _parts(rows, paths, store, ffmpeg, container, video, tools, text, check, tell, stop, cutter):
    """Make the parts that are missing. Returns (file names, how many were there, what was drawn), or dict(exit_code, said) when the encoder fails."""
    names = [name_of(r["request"], paths, r["files"], r["clauses"], video, tools) + "." + container for r in rows]
    there = [(store / n).is_file() for n in names]
    now = time.time()
    for n, found in zip(names, there):
        if found:
            os.utime(store / n, (now, now))
    total, done, observations = sum(r["frames"] for r in rows), sum(r["frames"] for r, t in zip(rows, there) if t), []
    tell(done / total)
    works = any(there)
    for row, name in zip(rows, names):
        check()
        if (store / name).is_file():      # also one made a moment ago: the same picture twice in a video
            continue
        part, files, clauses = row["request"], row["files"], row["clauses"]
        if any(c.get("kind") == "text" for c in part["sequence"]["clips"]):
            drawn = text(part)
            observations += drawn["observations"]
            files, clauses = cutter.closer(part, row["reads"], paths, *commands(compile_graph(part, paths, text_resources=drawn["resources"], sound=False)))
            clauses = cutter.only(clauses, row["skip"], row["frames"])
        argv, graph = written(files, clauses)
        making = store / (name + ".making." + container)
        before = done
        try:
            with managed_graph(graph, store.parent) as script:
                command = [ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-y", "-filter_complex_threads", CORES, *argv, *graph_arguments(script),
                               "-map", "[vout]", "-an", "-frames:v", str(row["frames"]), "-threads", CORES, *video, "-fps_mode", "passthrough",
                               "-progress", "pipe:1", "-nostats", "-f", container, str(making)]
                # A graphics card that is busy for a moment refuses a new encode: one that worked before is asked again.
                for pause in (*(AGAIN if works else ()), None):
                    code, said = run(command, check, lambda micro: tell(min(1, (before + min(row["frames"], micro * float(cutter.fps) / MICRO)) / total)), stop)
                    if not code or pause is None:
                        break
                    (stop or threading.Event()).wait(pause)
                    check()
            if code or not making.is_file():
                return dict(exit_code=code, said=said)
            works = True
            os.replace(making, store / name)
        finally:
            making.unlink(missing_ok=True)
        done += row["frames"]
        tell(done / total)
        prune(store, keep=set(names))
    return names, sum(there), observations


def _join(request, paths, store, names, rows, cutter, ffmpeg, ffprobe, container, rest, output, check, stop):
    """Put the parts and the sound into one file and look whether every picture is in its place."""
    listing = store / (Path(output).stem + ".txt")
    listing.write_text("ffconcat version 1.0\n" + "".join("file %s\nduration %.9f\n" % (n, float(r["frames"] / cutter.fps)) for n, r in zip(names, rows)), encoding="ascii")
    try:
        sound = compile_sound(request, paths)
        with managed_graph(sound["filter_complex"], store.parent) as script:
            code, _ = run([ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-y", *sound["input_arguments"], "-f", "concat", "-safe", "0", "-i", str(listing),
                           *graph_arguments(script), "-map", "%d:v:0" % sound["inputs"], "-map", "[aout]", "-c:v", "copy", *(["-tag:v", "apch"] if container == "mov" else []),
                           *rest, "-ar", "48000", "-ac", "2", "-progress", "pipe:1", "-nostats", "-f", container, str(output)], check, stop=stop)
        check()
        return code == 0 and in_order(ffprobe, output, cutter.count, cutter.fps)
    finally:
        listing.unlink(missing_ok=True)
