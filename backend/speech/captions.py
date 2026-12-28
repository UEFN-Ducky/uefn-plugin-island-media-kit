"""Caption tracks of a sequence: ``sequence.captions = {tracks: [{id, name, lang, kind, show, style, of, cues}]}``.

A cue is tied to its source, not to the timeline: ``{id, m: media, s, e: ms in the source, text, w: [ms from
s where each word starts]}``. Where it shows is worked out from the clips each time (``pieces``), so a cut splits
it, a moved clip takes it along and a speed ramp retimes it, without touching the track. A cue with ``at`` and
``to`` instead of ``m`` stands at a fixed time of the video. ``lock`` keeps a cue when the track is made again.
ui/captions.js works the pieces out the same way.
"""
from __future__ import annotations
from bisect import bisect_right
from copy import deepcopy
import json
import math
import re

from ..edit import timeline as tl
from ..edit.fields import Field, register
from ..edit.presets import FONTS
from ..render import hooks
from .engines import spread
from .transcribe import norm, rows_of

KINDS = ("verbatim", "condensed", "speakers", "sounds")
MODES = ("plain", "word", "fill", "pop")  # highlight nothing, the word said now, all said so far, or show one word at a time
STYLE = dict(font="Geist", weight=700, size=34, color="var(--fg-inverse)", outline=2, outlineColor="var(--bg)", bg=None,
             y=.86, chars=42, lines=2, mode="plain", hi="var(--amber)", upper=False)
STYLES = dict(
    clean=dict(name="Clean", style={}),
    box=dict(name="Box", style=dict(outline=0, bg="color-mix(in srgb, var(--bg) 75%, transparent)")),
    highlight=dict(name="Highlight", style=dict(weight=800, size=44, mode="word", chars=26, y=.8)),
    karaoke=dict(name="Karaoke", style=dict(weight=800, size=44, mode="fill", chars=26, y=.8)),
    punch=dict(name="One word", style=dict(font="Anton", weight=400, size=84, outline=4, mode="pop", y=.72, upper=True)))
FILLERS = {"um", "uh", "uhm", "erm", "er", "hmm", "mm", "mmm"}
MAX_BYTES = 190_000
PAD = 400  # ms a cue stays after its last word when nothing follows
SPEED = 20  # characters a second that can still be read


def caption_words(text):
    return [w for w in re.split(r"[ \t]+|(\n)", str(text or "")) if w]


def said_words(text):
    return [w for w in caption_words(text) if w != "\n"]


def clean_text(text):
    lines = [" ".join(line.split()) for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(line for line in lines if line)[:500]


def starts_for(text, span):
    """Word starts in ms from the cue's start, by length: for words nobody timed."""
    return [int(row[0]) for row in spread(" ".join(said_words(text)), 0, span)]


def _style(value):
    if not isinstance(value, dict) or set(value) - set(STYLE):
        raise ValueError("Unknown caption style setting: " + ", ".join(sorted(set(value) - set(STYLE)) if isinstance(value, dict) else ["style"]))
    out = {}
    limits = dict(weight=(100, 900), size=(12, 200), outline=(0, 20), y=(.05, .95), chars=(8, 80), lines=(1, 4))
    for key, item in value.items():
        if key in limits:
            low, high = limits[key]
            if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) or not low <= item <= high:
                raise ValueError("%s goes from %s to %s" % (key, low, high))
        elif key == "upper":
            if not isinstance(item, bool):
                raise ValueError("upper must be true or false")
        elif key == "font" and item not in {f[0] for f in FONTS}:
            raise ValueError("font must be one of " + ", ".join(f[0] for f in FONTS))
        elif key == "mode" and item not in MODES:
            raise ValueError("mode must be one of " + ", ".join(MODES))
        elif key == "bg" and item is None:
            pass
        elif not isinstance(item, str) or len(item) > 120:
            raise ValueError(key + " must be a short text")
        if item != STYLE[key]:
            out[key] = item
    return out


def checked(value):
    """The sequence field, checked. None when there is no track left."""
    if value is None:
        return None
    tracks, seen = [], set()
    for track in value.get("tracks") or []:
        if not isinstance(track, dict) or not str(track.get("id") or "") or track["id"] in seen:
            raise ValueError("Every caption track needs its own id")
        seen.add(track["id"])
        cues, ids = [], set()
        for cue in track.get("cues") or []:
            tied = bool(cue.get("m"))
            a, b = (cue.get("s"), cue.get("e")) if tied else (cue.get("at"), cue.get("to"))
            if not cue.get("id") or cue["id"] in ids or not all(isinstance(v, int) and not isinstance(v, bool) for v in (a, b)) or not 0 <= a < b:
                raise ValueError("A caption needs an id, a text and an end after its start")
            ids.add(cue["id"])
            text = clean_text(cue.get("text"))
            words = said_words(text)
            if not words:
                raise ValueError("A caption needs a text")
            starts = cue.get("w")
            if not isinstance(starts, list) or len(starts) != len(words) or any(not isinstance(v, int) or v < 0 for v in starts):
                starts = starts_for(text, b - a)
            row = dict(id=cue["id"], text=text, w=starts, **(dict(m=cue["m"], s=a, e=b) if tied else dict(at=a, to=b)))
            row.update({k: cue[k] for k in ("lock", "speaker", "orig") if cue.get(k)})
            cues.append(row)
        kind = track.get("kind") or "verbatim"
        if kind not in KINDS + ("import", "translation"):
            raise ValueError("Unknown caption kind")
        row = dict(id=str(track["id"]), name=str(track.get("name") or "Captions")[:60], lang=str(track.get("lang") or "")[:20], kind=kind,
                   show=track.get("show") is True, style=_style(track.get("style") or {}), cues=cues)
        if track.get("of"):
            row["of"] = str(track["of"])
        tracks.append(row)
    return dict(tracks=tracks) if tracks else None


register("speech", sequence=dict(captions=Field(None, kind="object", check=checked)))


# ---- where a cue shows -------------------------------------------------------------------------------------------

def audible(seq, clip):
    lanes = seq.get("lanes") or []
    lane = next((l for l in lanes if l.get("id") == clip.get("track")), {})
    if clip.get("muted") or lane.get("mute") or float(clip.get("volume", 1)) <= 0:
        return False
    return lane.get("solo") or not any(l.get("solo") for l in lanes)


def clock(clip):
    """source second -> second into the clip; None for a clip that plays (partly) backwards."""
    if hooks.clock_of(clip) is None:
        begin, speed = float(clip["in"]), float(clip.get("speed") or 1)
        return lambda x: (x - begin) / speed
    length = hooks.clip_length(clip)
    count = max(2, min(20000, int(length * 20) + 2))
    times = [length * i / (count - 1) for i in range(count)]
    source = [hooks.source_at(clip, p) for p in times]
    if any(b < a - 1e-4 for a, b in zip(source, source[1:])):
        return None

    def at(x):
        i = min(count - 2, max(0, bisect_right(source, x) - 1))
        gap = source[i + 1] - source[i]
        return times[i] + (times[i + 1] - times[i]) * (min(1., max(0., (x - source[i]) / gap)) if gap > 1e-9 else 0.)
    return at


def pieces(seq, track):
    """The track on the timeline: ``[{cue, start, end, text, words: [[start, text]], speaker}]`` in seconds, sorted."""
    out, seen = [], set()
    by_media = {}
    for cue in track.get("cues") or []:
        if cue.get("m"):
            by_media.setdefault(cue["m"], []).append(cue)
        else:
            starts = [(cue["at"] + w) / 1000 for w in cue["w"]]
            out.append(dict(cue=cue["id"], start=cue["at"] / 1000, end=cue["to"] / 1000, text=cue["text"],
                            words=[list(row) for row in zip(starts, said_words(cue["text"]))], speaker=cue.get("speaker", "")))
    for clip in seq.get("clips") or []:
        cues = by_media.get(clip.get("mediaId"))
        if not cues or not audible(seq, clip):
            continue
        begin, stop, start = float(clip["in"]), float(clip["out"]), float(clip["start"])
        at = None
        for cue in cues:
            if cue["e"] / 1000 <= begin or cue["s"] / 1000 >= stop:
                continue
            words = said_words(cue["text"])
            # A word belongs to the clip its beginning is in; 60 ms of grace for a cut right on the word.
            inside = [i for i, w in enumerate(cue["w"]) if begin <= (cue["s"] + w + 60) / 1000 < stop]
            if not inside:
                continue
            at = at or clock(clip)
            if at is None:
                break
            first, last = inside[0], inside[-1]
            a = max(begin, (cue["s"] + (cue["w"][first] if first else 0)) / 1000)
            b = min(stop, (cue["s"] + cue["w"][last + 1]) / 1000 if last + 1 < len(words) else cue["e"] / 1000)
            row = dict(cue=cue["id"], start=start + at(a), end=start + at(b), clip=clip.get("id"),
                       text=cue["text"] if len(inside) == len(words) else " ".join(words[i] for i in inside),
                       words=[[start + at(max(begin, (cue["s"] + cue["w"][i]) / 1000)), words[i]] for i in inside], speaker=cue.get("speaker", ""))
            key = (cue["id"], round(row["start"], 1))
            if row["end"] - row["start"] > .02 and key not in seen:  # a clip and its own detached sound say it once
                seen.add(key)
                out.append(row)
    return sorted(out, key=lambda r: (r["start"], r["end"]))


def wrap(text, chars):
    """Lines of at most ``chars``, two of them about as long as each other. A line break in the text stays."""
    if "\n" in text:
        return text.split("\n")
    words = text.split()
    if len(text) <= chars or len(words) < 2:
        return [text]
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    two = [" ".join(words[:best]), " ".join(words[best:])]
    if max(map(len, two)) <= chars:
        return two
    lines = [""]
    for word in words:
        if lines[-1] and len(lines[-1]) + 1 + len(word) > chars:
            lines.append("")
        lines[-1] = (lines[-1] + " " + word).strip()
    return lines


# ---- cues from a transcript --------------------------------------------------------------------------------------

def timed(doc, kind="verbatim"):
    """Transcript -> ``[start ms, end ms, word, speaker]``; a corrected run is spread over its time."""
    out = []
    for row in rows_of(doc):
        for start, end, word, _ in spread(row["text"], row["start"] * 1000, row["end"] * 1000):
            if kind == "condensed" and (norm(word) in FILLERS or (out and norm(word) and norm(out[-1][2]) == norm(word))):
                continue
            out.append([int(start), int(end), word, row.get("speaker", "")])
    return out


def cues_of(media_id, words, limit=84, make_id=None, label=False):
    """Cut timed words into cues: at a pause, a new speaker, the end of a sentence, or when it gets too long to read."""
    make_id = make_id or (lambda: tl.uid()[:8])
    groups, group = [], []

    def size(rows):
        return sum(len(r[2]) + 1 for r in rows) - 1
    for row in words:
        if group:
            before = group[-1]
            full = size(group) + 1 + len(row[2]) > limit or row[1] - group[0][0] > 6000
            if (row[0] - before[1] > 700 or row[3] != before[3] or full
                    or (re.search(r"[.!?…]$", before[2]) and size(group) >= 12)):
                rest = []
                if full:  # rather stop at a comma in the second half than anywhere
                    comma = next((i for i in range(len(group) - 1, len(group) // 2 - 1, -1) if re.search(r"[,;:]$", group[i][2])), None)
                    if comma is not None and comma < len(group) - 1:
                        group, rest = group[:comma + 1], group[comma + 1:]
                groups.append(group)
                group = rest
        group.append(row)
    if group:
        groups.append(group)
    out, talking = [], None
    for i, rows in enumerate(groups):
        start = rows[0][0]
        following = groups[i + 1][0][0] if i + 1 < len(groups) else rows[-1][1] + PAD
        end = max(start + 1, rows[-1][1], min(rows[-1][1] + PAD, following))
        text, starts = " ".join(r[2] for r in rows), [r[0] - start for r in rows]
        if label and rows[0][3] and rows[0][3] != talking:
            name = rows[0][3] + ":"
            text, starts = name + " " + text, [0] * len(name.split()) + starts
        talking = rows[0][3]
        cue = dict(id=make_id(), m=media_id, s=start, e=end, text=text, w=starts)
        if rows[0][3]:
            cue["speaker"] = rows[0][3]
        out.append(cue)
    return out


# ---- SRT and WebVTT ----------------------------------------------------------------------------------------------

def _stamp(seconds, dot):
    ms = int(round(seconds * 1000))
    return "%02d:%02d:%02d%s%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, dot, ms % 1000)


def write(rows, style, form):
    style = {**STYLE, **style}
    out = ["WEBVTT", ""] if form == "vtt" else []
    for i, row in enumerate(rows, 1):
        text = "\n".join(wrap(row["text"], int(style["chars"])))
        if form == "vtt":
            text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        dot = "." if form == "vtt" else ","
        out += [str(i), _stamp(row["start"], dot) + " --> " + _stamp(row["end"], dot), text, ""]
    return "\n".join(out)


def read(text):
    """Cues of an SRT or WebVTT text: ``[(start ms, end ms, text)]``."""
    out = []
    stamp = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
    for block in re.split(r"\n\s*\n", str(text or "").lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")):
        lines = block.strip("\n").split("\n")
        spot = next((i for i, line in enumerate(lines[:3]) if "-->" in line), None)
        found = re.match(r"\s*" + stamp + r"\s*-->\s*" + stamp, lines[spot]) if spot is not None else None
        if not found:
            continue
        parts = [int((v or "0").ljust(3, "0") if i % 4 == 3 else v or 0) for i, v in enumerate(found.groups())]
        start, end = (((p[0] * 60 + p[1]) * 60 + p[2]) * 1000 + p[3] for p in (parts[:4], parts[4:]))
        said = re.sub(r"<[^>]*>|\{\\[^}]*\}", "", "\n".join(lines[spot + 1:]))
        for code, char in (("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " "), ("&amp;", "&")):
            said = said.replace(code, char)
        said = clean_text(said)
        if said and end > start:
            out.append((start, end, said))
    return sorted(out)


# ---- checks ------------------------------------------------------------------------------------------------------

def fixed_words(text, names):
    """What a translation must keep as it is: the project's own words, codes and numbers."""
    low = " " + re.sub(r"[^\w-]+", " ", text).casefold() + " "
    keep = [n for n in names if (" " + re.sub(r"[^\w-]+", " ", n).strip().casefold() + " ") in low]
    return list(dict.fromkeys(keep + re.findall(r"\d+(?:[-.,:]\d+)*", text)))


def lost_words(orig, text, names):
    return [w for w in fixed_words(orig, names) if w.casefold() not in text.casefold()]


def glyphs(style):
    """Every character the style's font can draw (Geist stands in for what a display font lacks)."""
    from ..edit.export_fonts import _coverage
    key = (style["font"], int(style["weight"]))
    if key not in _GLYPHS:
        _GLYPHS[key] = frozenset().union(*(_coverage(f["unicodeRange"]) for f in faces(style) + faces(STYLE)))
    return _GLYPHS[key]


def faces(style):
    from ..render.context import font_bundles
    key = (style["font"], int(style["weight"]), "normal")
    return [f for b in font_bundles().values() for f in b["faces"] if (f["family"], int(f["weight"]), f["style"]) == key]


_GLYPHS = {}


def problems(seq, track, base=None, names=()):
    """What a viewer would trip over, each with its time."""
    style = {**STYLE, **track["style"]}
    rows, out = pieces(seq, track), []

    def add(code, row, text):
        out.append(dict(code=code, cue=row.get("cue", ""), at=round(row.get("start", 0), 3), text=text))
    for i, row in enumerate(rows):
        span = row["end"] - row["start"]
        size = len(row["text"].replace("\n", " "))
        if i and row["start"] < rows[i - 1]["end"] - .01:
            add("overlap", row, "Two captions at once")
        if span < .5 and style["mode"] != "pop":
            add("short", row, "On screen for only %.1f s" % span)
        elif size / span > SPEED:
            add("fast", row, "%d characters a second, %d can be read" % (size / span, SPEED))
        if style["mode"] != "pop":
            lines = wrap(row["text"], int(style["chars"]))
            if len(lines) > style["lines"]:
                add("lines", row, "%d lines, the style has %d" % (len(lines), style["lines"]))
            elif max(map(len, lines)) > style["chars"]:
                add("long", row, "A line is longer than %d characters" % style["chars"])
        text = row["text"].upper() if style["upper"] else row["text"]
        missing = sorted({c for c in text if not c.isspace() and ord(c) not in glyphs(style)})
        if missing:
            add("glyph", row, style["font"] + " can't draw " + " ".join(missing))
        for clip in seq.get("clips") or []:
            if clip.get("kind") == "text" and tl.end({"speed": 1, **clip}) > row["start"] and clip["start"] < row["end"]:
                height = float(clip["ty"] if clip.get("ty") is not None else .5) + float(clip.get("y") or 0) / 100
                if abs(height - style["y"]) < .1:
                    add("covered", row, "On top of the text \u201c" + str(clip.get("text") or "")[:30] + "\u201d")
                    break
    tied = {c["m"] for c in track["cues"] if c.get("m")}
    for clip in seq.get("clips") or []:
        if clip.get("mediaId") in tied and audible(seq, clip) and clock(clip) is None:
            add("backwards", dict(start=clip["start"]), "This clip plays backwards, so its speech has no captions")
    if base:
        before = {c["id"]: c for c in base["cues"]}
        for cue in track["cues"]:
            now = before.get(cue["id"])
            where = next((r for r in rows if r["cue"] == cue["id"]), dict(cue=cue["id"]))
            if now and now["text"] != cue.get("orig"):
                add("changed", where, "The original changed after it was translated")
            lost = lost_words(cue.get("orig") or "", cue["text"], names)
            if lost:
                add("name", where, "Missing in the translation: " + ", ".join(lost))
        gone = set(before) - {c["id"] for c in track["cues"]}
        if gone:
            add("untranslated", dict(), "%d captions have no translation yet" % len(gone))
    return sorted(out, key=lambda r: r["at"])


def build(api, core, actions) -> dict:
    from . import captions_draw
    captions_draw.FOLDER[0] = getattr(api, "local_dir", None)

    def view(project_id, sequence_id):
        pid = core.safe_id(project_id)
        project = core.get_project(pid)
        if not project:
            raise ValueError("Open a project first.")
        return pid, project, sequence(project, sequence_id)

    def sequence(project, sequence_id):
        video = project["video"]
        ident = sequence_id or video.get("seqCur")
        seq = next((q for q in tl.sequence_list(video) if q["id"] == ident), None)
        if seq is None:
            raise ValueError("That video is not in this project.")
        return seq

    def names(pid):
        kept = core.data.get("speechwords." + pid) or {}
        return list(dict.fromkeys(list(kept.get("words") or []) + list((kept.get("replace") or {}).values())))

    def tracks_of(seq):
        return ((seq.get("captions") or {}).get("tracks")) or []

    def track_of(seq, track_id):
        rows = tracks_of(seq)
        found = next((t for t in rows if t["id"] == track_id), None) if track_id else (rows[0] if rows else None)
        if found is None:
            raise ValueError("That caption track is not in this video." if track_id else "This video has no captions yet. Make them with imk_captions_make.")
        return found

    def change(project_id, sequence_id, command, fn, origin_id):
        """Edit one video's caption tracks: fn(seq, tracks, project) works on the list in place and returns what to answer."""
        pid, answer, result = core.safe_id(project_id), {}, {}

        def mutate(doc):
            seq = sequence(doc, sequence_id)
            tracks = deepcopy(tracks_of(seq))
            answer.clear()
            answer.update(fn(seq, tracks, doc) or {})
            value = checked(dict(tracks=tracks))
            if value and len(json.dumps(value).encode("utf-8")) > MAX_BYTES:
                raise ValueError("These captions are too long for one video.")
            row = next(q for q in doc["video"]["seqs"] if q["id"] == seq["id"])
            if value:
                row["captions"] = value
            else:
                row.pop("captions", None)
            exports = dict(doc["video"].get("exports") or {})
            exports.pop(seq.get("vMode", "trailer"), None)
            doc["video"]["exports"] = exports
            answer["sequence_id"] = seq["id"]
            return doc
        for _attempt in range(3):
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            result = core.mutate(pid, project["revision"], command, mutate, origin_id=origin_id)
            if result.get("code") != "revision_conflict":
                break
        return dict(ok=True, revision=result["revision"], **answer) if result.get("ok") else result

    def safely(fn):
        try:
            return fn()
        except Exception as exc:
            return core._error(exc)

    def imk_captions_make(project_id="", sequence_id="", kind="verbatim", style="clean", name="", track_id="", show=True, origin_id=""):
        """Make a caption track for a video from the transcripts of its files (imk_transcribe first), or with
        track_id make that track again: its style and every locked caption stay. kind: verbatim, condensed
        (no um and uh), speakers (says who talks) or sounds (also names music and effects). style: clean, box,
        highlight, karaoke or punch. The captions follow cuts, moves and speed changes by themselves."""
        def run():
            if kind not in KINDS:
                raise ValueError("kind must be one of " + ", ".join(KINDS))
            if style not in STYLES:
                raise ValueError("style must be one of " + ", ".join(STYLES))
            pid = core.safe_id(project_id)

            def fn(seq, tracks, project):
                old = next((t for t in tracks if t["id"] == track_id), None) if track_id else None
                if track_id and old is None:
                    raise ValueError("That caption track is not in this video.")
                if old and old["kind"] in ("translation", "import"):
                    raise ValueError("Only a track made from speech can be made again.")
                what = old["kind"] if old else kind
                look = {**STYLE, **(old["style"] if old else STYLES[style]["style"])}
                locked = [c for c in (old["cues"] if old else []) if c.get("lock")]
                rows = {m["id"]: m for m in project["video"]["media"]}
                used = {}
                for clip in seq.get("clips") or []:
                    if clip.get("mediaId") in rows and audible(seq, clip):
                        used.setdefault(clip["mediaId"], []).append((float(clip["in"]) * 1000, float(clip["out"]) * 1000))
                cues, missing, languages = [], [], []
                for mid in used:
                    row = rows[mid]
                    doc = core.data.get("transcript." + pid + "." + mid)
                    if what == "sounds" and (row.get("music") or row.get("sfx")):
                        label = "[music]" if row.get("music") else "[" + re.sub(r"\.\w+$", "", str(row.get("name") or "sound"))[:40].lower() + "]"
                        end = int(min(2500, float(row.get("duration") or 1) * 1000))
                        cues.append(dict(id=tl.uid()[:8], m=mid, s=0, e=max(1, end), text=label, w=starts_for(label, end)))
                        continue
                    if not doc:
                        if row.get("kind") in ("video", "audio") and not row.get("music") and not row.get("sfx"):
                            missing.append(dict(media_id=mid, name=row.get("name", "")))
                        continue
                    if doc.get("language"):
                        languages.append(doc["language"])
                    mine = [c for c in locked if c.get("m") == mid]
                    words = [w for w in timed(doc, what) if not any(c["s"] <= w[0] + 60 < c["e"] for c in mine)]
                    # Words on either side of a locked caption never share a new one.
                    parts, edges = [[]], sorted(c["s"] for c in mine)
                    for word in words:
                        while edges and word[0] >= edges[0]:
                            edges.pop(0)
                            parts.append([])
                        parts[-1].append(word)
                    for part in parts:
                        for cue in cues_of(mid, part, limit=int(look["chars"] * look["lines"]), label=what == "speakers"):
                            following = min([c["s"] for c in mine if c["s"] > cue["s"]], default=cue["e"])
                            cue["e"] = max(cue["s"] + 1, min(cue["e"], following))
                            cues.append(cue)
                cues += locked
                if not cues:
                    raise ValueError("Nothing is said in this video yet: " + (", ".join(m["name"] for m in missing[:5]) + " have no transcript. Run imk_transcribe for them first."
                                                                              if missing else "none of its clips has speech."))
                if len(json.dumps(cues).encode("utf-8")) > MAX_BYTES - 20_000:  # long recordings: keep what is near the used parts
                    cues = [c for c in cues if c.get("lock") or not c.get("m") or any(a - 30000 < c["e"] and c["s"] < b + 30000 for a, b in used.get(c["m"], []))]
                cues.sort(key=lambda c: (c.get("m") or "", c.get("s", c.get("at", 0))))
                if old:
                    # A caption that comes back the same keeps its id, so its translation stays with it.
                    same = {(c.get("m"), c.get("s"), c["text"]): c["id"] for c in old["cues"]}
                    for cue in cues:
                        cue["id"] = same.get((cue.get("m"), cue.get("s"), cue["text"]), cue["id"])
                    old["cues"] = cues
                    track = old
                else:
                    track = dict(id=tl.uid()[:8], name=str(name or "").strip() or "Captions", lang=max(set(languages), key=languages.count) if languages else "",
                                 kind=kind, show=bool(show), style=dict(STYLES[style]["style"]), cues=cues)
                    tracks.append(track)
                shown = pieces(seq, track)
                return dict(track_id=track["id"], captions=len(shown), locked=len(locked), no_transcript=missing,
                            problems=len(problems(seq, checked(dict(tracks=[track]))["tracks"][0])))
            return change(project_id, sequence_id, "imk_captions_make", fn, origin_id)
        return safely(run)

    def imk_captions_get(project_id="", sequence_id="", track_id="", offset=0, limit=300):
        """The caption tracks of a video and, for one track (the first when track_id is empty), every caption
        where it shows now: start and end in seconds of the video, text, speaker and cue id for
        imk_captions_edit. A caption split by a cut comes more than once with the same cue id."""
        def run():
            _pid, project, seq = view(project_id, sequence_id)
            tracks = [dict({k: t.get(k) for k in ("id", "name", "lang", "kind", "show", "of")}, style={**STYLE, **t["style"]}, cues=len(t["cues"])) for t in tracks_of(seq)]
            if not tracks:
                return dict(ok=True, tracks=[], captions=[], total=0, revision=project["revision"])
            track = track_of(seq, track_id)
            locks = {c["id"] for c in track["cues"] if c.get("lock")}
            rows = [dict(cue=r["cue"], start=round(r["start"], 3), end=round(r["end"], 3), text=r["text"], speaker=r["speaker"], locked=r["cue"] in locks) for r in pieces(seq, track)]
            first, size = max(0, int(offset or 0)), min(2000, max(1, int(limit or 300)))
            return dict(ok=True, tracks=tracks, track_id=track["id"], captions=rows[first:first + size], total=len(rows),
                        next_offset=first + size if first + size < len(rows) else None, revision=project["revision"])
        return safely(run)

    def imk_captions_edit(project_id="", sequence_id="", track_id="", cue_id="", text=None, start=None, end=None, lock=None, remove=False, origin_id=""):
        """Change one caption: its text (a line break stays), when it shows (start and end in seconds of the
        video), lock it or remove it. Only the caption changes, never a clip. A changed caption is locked, so
        making the track again keeps it; lock=false gives it back."""
        def run():
            def fn(seq, tracks, _project):
                track = track_of(dict(captions=dict(tracks=tracks)), track_id)
                cue = next((c for c in track["cues"] if c["id"] == cue_id), None)
                if cue is None:
                    raise ValueError("That caption is not in this track.")
                if remove:
                    track["cues"].remove(cue)
                    return dict(track_id=track["id"], removed=cue_id)
                first, last = ("s", "e") if cue.get("m") else ("at", "to")
                if start is not None or end is not None:
                    shown = [r for r in pieces(seq, track) if r["cue"] == cue_id]
                    if not shown:
                        raise ValueError("This caption is cut out of the video now.")
                    a = tl.number(shown[0]["start"] if start is None else start, "start")
                    b = tl.number(shown[-1]["end"] if end is None else end, "end")
                    if not 0 <= a < b:
                        raise ValueError("A caption must end after it starts.")
                    if cue.get("m"):
                        clip = next(c for c in seq["clips"] if c["id"] == shown[0]["clip"])
                        if len(shown) > 1 or a < clip["start"] - .01 or b > clip["start"] + hooks.clip_length(clip) + .01:
                            raise ValueError("Keep this caption inside its clip, or make it in a track of its own.")
                        a, b = (hooks.source_at(clip, t - clip["start"]) for t in (a, b))
                    old = cue[last] - cue[first]
                    cue[first], cue[last] = int(round(a * 1000)), int(round(b * 1000))
                    cue["w"] = [int(w * (cue[last] - cue[first]) / old) for w in cue["w"]]
                if text is not None:
                    written = clean_text(text)
                    if not said_words(written):
                        raise ValueError("Write the caption, or remove it.")
                    if len(said_words(written)) != len(cue["w"]):
                        cue["w"] = starts_for(written, cue[last] - cue[first])
                    cue["text"] = written
                cue["lock"] = bool(lock) if lock is not None else True
                return dict(track_id=track["id"], cue=cue)
            return change(project_id, sequence_id, "imk_captions_edit", fn, origin_id)
        return safely(run)

    def imk_captions_style(project_id="", sequence_id="", track_id="", preset="", style=None, show=None, name=None, remove=False, origin_id=""):
        """How a caption track looks: preset (clean, box, highlight, karaoke, punch) and single settings on top in
        style (font, weight, size, color, outline, outlineColor, bg, y 0-1 from the top, chars and lines, mode
        plain / word / fill / pop, hi for the highlight, upper). show=true draws it in the picture and in
        the export; leave it off for a track that only goes out as a file. name renames, remove deletes the track."""
        def run():
            if preset and preset not in STYLES:
                raise ValueError("preset must be one of " + ", ".join(STYLES))

            def fn(_seq, tracks, _project):
                track = track_of(dict(captions=dict(tracks=tracks)), track_id)
                if remove:
                    tracks[:] = [t for t in tracks if t["id"] != track["id"] and t.get("of") != track["id"]]
                    return dict(removed=track["id"])
                if preset:
                    track["style"] = dict(STYLES[preset]["style"])
                track["style"] = _style({**track["style"], **(style or {})})
                if not faces({**STYLE, **track["style"]}):
                    raise ValueError("That font has no such weight.")
                if show is not None:
                    track["show"] = bool(show)
                if name is not None:
                    track["name"] = " ".join(str(name).split()) or track["name"]
                return dict(track_id=track["id"], style={**STYLE, **track["style"]}, show=track["show"])
            return change(project_id, sequence_id, "imk_captions_style", fn, origin_id)
        return safely(run)

    def imk_captions_check(project_id="", sequence_id="", track_id=""):
        """Look for captions a viewer would trip over: two at once, too fast or too short to read, too many or too
        long lines, letters the font lacks, a title in the same place, speech played backwards, and in a
        translation names that got lost or originals that changed. Every one has its time."""
        def run():
            pid, _project, seq = view(project_id, sequence_id)
            found = []
            for track in ([track_of(seq, track_id)] if track_id else tracks_of(seq)):
                base = next((t for t in tracks_of(seq) if t["id"] == track.get("of")), None)
                found += [dict(p, track_id=track["id"]) for p in problems(seq, track, base, names(pid))]
            return dict(ok=True, problems=found[:500], total=len(found))
        return safely(run)

    def imk_captions_translate(project_id="", sequence_id="", track_id="", language="", lines=None, origin_id=""):
        """A track in another language beside the original, with the same times. Call it with language only: it
        answers the lines still to translate ({id, text, keep}). Translate them yourself and call again with
        lines={id: translation}. Words in keep (names, codes, numbers) must stay as they are; a line that
        loses one is refused. Lines translated before are filled in by themselves."""
        def run():
            lang = str(language or "").strip()
            if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang):
                raise ValueError("Give the language as a code like es or bg.")
            if lines is not None and not isinstance(lines, dict):
                raise ValueError("lines maps a caption id to its translation.")
            pid, project, seq = view(project_id, sequence_id)
            base = track_of(seq, track_id)
            if base.get("of"):
                raise ValueError("Translate the original track, not a translation.")
            key, fixed = "captionmemory." + pid, names(pid)
            memory = core.data.get(key) or {}
            known = memory.setdefault(lang, {})
            unknown = [i for i in (lines or {}) if i not in {c["id"] for c in base["cues"]}]
            if unknown:
                raise ValueError("Not in this track: " + ", ".join(map(str, unknown[:5])))
            refused = []
            for cue in base["cues"]:
                written = clean_text((lines or {}).get(cue["id"]))
                if not written:
                    continue
                lost = lost_words(cue["text"], written, fixed)
                if lost:
                    refused.append(dict(id=cue["id"], missing=lost))
                else:
                    known[cue["text"]] = written
            here = next((t for t in tracks_of(seq) if t.get("of") == base["id"] and t["lang"] == lang), None)
            done = {c["id"]: c for c in (here or {}).get("cues") or []}
            cues, left = [], []
            for cue in base["cues"]:
                old, text = done.get(cue["id"]), known.get(cue["text"])
                if old and old.get("lock") and old.get("orig") == cue["text"] and cue["id"] not in (lines or {}):
                    text = old["text"]  # corrected by hand
                if text is None:
                    left.append(dict(id=cue["id"], text=cue["text"], keep=fixed_words(cue["text"], fixed)))
                    continue
                span = cue["e"] - cue["s"] if cue.get("m") else cue["to"] - cue["at"]
                row = {**{k: v for k, v in cue.items() if k not in ("lock", "w")}, "text": text, "orig": cue["text"], "w": starts_for(text, span)}
                if old and old.get("lock") and text == old["text"]:
                    row["lock"] = True
                cues.append(row)
            if not cues:
                return dict(ok=True, track_id=here["id"] if here else "", translated=0, left=left[:300], left_total=len(left), refused=refused, revision=project["revision"])

            def fn(_seq, tracks, _project):
                track = next((t for t in tracks if t.get("of") == base["id"] and t["lang"] == lang), None)
                if track is None:
                    track = dict(id=tl.uid()[:8], name=base["name"] + " " + lang, lang=lang, kind="translation", of=base["id"], show=False, style=dict(base["style"]))
                    tracks.append(track)
                track["cues"] = cues
                return dict(track_id=track["id"], translated=len(cues), left=left[:300], left_total=len(left), refused=refused)
            made = change(project_id, seq["id"], "imk_captions_translate", fn, origin_id)
            if made.get("ok") and lines:
                memory[lang] = dict(list(known.items())[-3000:])
                core.data.put(key, memory)
            return made
        return safely(run)

    def imk_captions_import(project_id="", sequence_id="", text="", name="", language="", style="clean", show=True, origin_id=""):
        """Add a caption track from the text of an SRT or WebVTT file. A caption that lies inside a clip with
        sound is tied to it, so it follows later cuts; the others keep their time."""
        def run():
            if style not in STYLES:
                raise ValueError("style must be one of " + ", ".join(STYLES))
            if len(str(text or "")) > 2_000_000:
                raise ValueError("That caption file is too large.")
            found = read(text)
            if not found:
                raise ValueError("No captions were found. Give the text of an SRT or WebVTT file.")

            def fn(seq, tracks, project):
                kinds = {m["id"]: m.get("kind") for m in project["video"]["media"]}
                clips = [c for c in seq.get("clips") or [] if kinds.get(c.get("mediaId")) in ("video", "audio") and audible(seq, c) and clock(c)]
                # Speech before music: the main track first, then the voice-over.
                rank = {l["id"]: 0 if l.get("main") else 1 if l.get("vo") else 2 for l in seq.get("lanes") or []}
                clips.sort(key=lambda c: rank.get(c.get("track"), 2))
                cues = []
                for start, end, said in found:
                    cue = dict(id=tl.uid()[:8], text=said)
                    clip = next((c for c in clips if c["start"] * 1000 <= start + 1 and end <= (c["start"] + hooks.clip_length(c)) * 1000 + 1), None)
                    if clip:
                        a, b = (int(round(hooks.source_at(clip, t / 1000 - clip["start"]) * 1000)) for t in (start, end))
                        cue.update(m=clip["mediaId"], s=max(0, a), e=b)
                    if not clip or cue["e"] <= cue["s"]:
                        cue = dict(id=cue["id"], text=said, at=start, to=end)
                    cues.append(cue)
                track = dict(id=tl.uid()[:8], name=" ".join(str(name or "").split()) or "Imported", lang=str(language or ""), kind="import", show=bool(show),
                             style=dict(STYLES[style]["style"]), cues=cues)
                tracks.append(track)
                return dict(track_id=track["id"], captions=len(cues), tied=sum(1 for c in cues if c.get("m")))
            return change(project_id, sequence_id, "imk_captions_import", fn, origin_id)
        return safely(run)

    def imk_captions_export(project_id="", sequence_id="", track_id="", format="srt"):
        """A caption track as the text of an SRT or WebVTT file (format srt or vtt), timed to the exported part of
        the video. Don't also show the track in the picture where a site adds the file itself."""
        def run():
            if format not in ("srt", "vtt"):
                raise ValueError("format must be srt or vtt.")
            _pid, _project, seq = view(project_id, sequence_id)
            track = track_of(seq, track_id)
            begin, stop = float(seq.get("inPt") or 0), float(seq["outPt"]) if seq.get("outPt") is not None else math.inf
            rows = [dict(r, start=max(0, r["start"] - begin), end=min(stop, r["end"]) - begin) for r in pieces(seq, track) if r["end"] > begin and r["start"] < stop]
            label = re.sub(r"[^\w-]+", "-", seq.get("name", "video") + ("." + track["lang"] if track["lang"] else "")).strip("-")
            return dict(ok=True, text=write(rows, track["style"], format), name=label + "." + format, captions=len(rows), shown_in_picture=track["show"])
        return safely(run)

    return dict(imk_captions_make=imk_captions_make, imk_captions_get=imk_captions_get, imk_captions_edit=imk_captions_edit, imk_captions_style=imk_captions_style,
                imk_captions_check=imk_captions_check, imk_captions_translate=imk_captions_translate, imk_captions_import=imk_captions_import, imk_captions_export=imk_captions_export)
