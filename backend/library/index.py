"""What happens when in one source: cuts, movement, loudness, beats and text on screen.

``analyse`` watches and listens to a file once, on this PC, and returns a small document of
measurements in source seconds. It is stored per file content (sha256), so moving clips on the
timeline or linking the file again never needs a second look."""
from __future__ import annotations
import array
import math
import operator
import sys
import tempfile
from pathlib import Path

from ..media.linked import _process
from ..media.shots import SAMPLE_FPS, SAMPLE_H, SAMPLE_W, survey
from . import ocr

VERSION = 1
SEGMENT = 600          # seconds decoded per run: bounded temp files, steady progress
BIN = .5               # seconds per stored movement and loudness value
TEXT_EVERY = 2
LEAD = 2               # seconds decoded before a run and dropped: a cut score needs a past
MAX_TEXT = 3000
RATE, HOP = 8000, 160  # 20 ms of sound
HOPS = RATE // HOP
FLOOR = -90.


def percentile(values, share):
    rows = sorted(values)
    return rows[min(len(rows) - 1, int(share * len(rows)))] if rows else 0.


def movement(raw, start, cuts):
    """Mean brightness change per BIN, 0..1; a change across a cut is not movement."""
    size, per_bin = SAMPLE_W * SAMPLE_H, int(BIN * SAMPLE_FPS)
    count = len(raw) // size
    at_cut = {math.ceil((c["seconds"] - start) * SAMPLE_FPS - 1e-6) for c in cuts}
    view, steps = memoryview(raw), []
    for n in range(count):
        if n == 0 or n in at_cut:
            steps.append(None)
            continue
        a, b = view[(n - 1) * size:n * size], view[n * size:(n + 1) * size]
        steps.append(sum(map(abs, map(operator.sub, a, b))) / size / 255)
    rows, last = [], 0.
    for n in range(0, count, per_bin):
        known = [v for v in steps[n:n + per_bin] if v is not None]
        last = sum(known) / len(known) if known else last
        rows.append(round(last, 4))
    return rows


class Listener:
    """Turns PCM blocks into one level (dBFS) per 20 ms."""
    def __init__(self):
        self.levels, self.rest = [], b""

    def take(self, block):
        block = self.rest + block
        whole = len(block) // (HOP * 2) * (HOP * 2)
        self.rest = block[whole:]
        pcm = array.array("h")
        pcm.frombytes(block[:whole])
        if sys.byteorder == "big":
            pcm.byteswap()
        for n in range(0, len(pcm), HOP):
            part = pcm[n:n + HOP]
            power = sum(map(operator.mul, part, part)) / HOP
            self.levels.append(max(FLOOR, 10 * math.log10(power / 1073741824)) if power else FLOOR)


def loudness(levels):
    """Loudest 100 ms of each BIN in dBFS: a short bang counts, a single click does not."""
    per_bin, rows = int(BIN * HOPS), []
    for n in range(0, len(levels), per_bin):
        part = levels[n:n + per_bin]
        rows.append(round(max(sum(part[k:k + 5]) / len(part[k:k + 5]) for k in range(0, len(part), 5)), 1))
    return rows


def beats(levels, window=20):
    """Sections with a steady beat: [{start, end, bpm, first, strength}]."""
    rise = [0.] + [min(12., max(0., max(b, -60) - max(a, -60))) for a, b in zip(levels, levels[1:])]
    size, found = window * HOPS, []
    for base in range(0, len(rise), size):
        part = rise[base:base + size]
        if len(part) < 6 * HOPS:
            continue
        mean = sum(part) / len(part)
        flat = [v - mean for v in part]
        # A beat smeared over neighbours still lines up when its period is not a whole hop.
        soft = [flat[k] + .6 * ((flat[k - 1] if k else 0) + (flat[k + 1] if k + 1 < len(flat) else 0))
                for k in range(len(flat))]
        power = sum(v * v for v in soft)
        if power < len(part) * .05:
            continue

        def match(lag):
            return sum(map(operator.mul, soft, soft[lag:])) / power * len(soft) / (len(soft) - lag)
        scores = {lag: match(lag) for lag in range(HOPS * 60 // 180, HOPS * 60 // 65 + 1)}
        strength = max(scores.values())
        # The shortest period that is nearly as good: twice the beat fits just as well.
        lag = next(k for k, v in scores.items() if v >= strength * .9)
        while lag + 1 in scores and scores[lag + 1] > scores[lag]:
            lag += 1
        if strength < .35:
            continue
        best = (-1e9, lag, 0)
        for step in range(-10, 11):
            period = lag + step / 10
            hits = int((len(soft) - 1) // period)
            for phase in range(int(period)):
                score = sum(soft[min(len(soft) - 1, int(phase + k * period + .5))] for k in range(hits)) / hits
                if score > best[0]:
                    best = (score, period, phase)
        _, period, phase = best
        row = dict(start=base / HOPS, end=(base + len(part)) / HOPS, bpm=round(60 * HOPS / period, 1),
                   first=round((base + phase) / HOPS, 3), strength=round(min(1, strength), 2))
        last = found[-1] if found else None
        if last and last["end"] == row["start"] and abs(last["bpm"] - row["bpm"]) <= last["bpm"] * .02:
            last.update(end=row["end"], strength=max(last["strength"], row["strength"]))
        else:
            found.append(row)
    return found


class TextLog:
    """Joins the same line read on neighbouring stills into one row with a start and an end."""
    def __init__(self):
        self.rows, self.open = [], {}

    def add(self, seconds, lines):
        for line in lines:
            key = "".join(ch for ch in line.casefold() if ch.isalnum())
            row = self.open.get(key)
            if row and seconds - row["end"] <= TEXT_EVERY * 2:
                row.update(end=seconds, seen=row["seen"] + 1)
            elif len(self.rows) < MAX_TEXT:
                row = dict(start=seconds, end=seconds, text=line, seen=1)
                self.rows.append(row)
                self.open[key] = row


def analyse(ffmpeg, path, check, duration, video=True, sound=None, text=True, progress=None):
    """Look at a whole source once. ``sound`` None: find out whether it has any."""
    duration = float(duration)
    result = dict(version=VERSION, duration=duration, bin=BIN, cuts=[], motion=[], loud=[], beats=[],
                  text=[], text_state="off", has_video=bool(video), has_sound=False)
    # The sound is quick to read: it counts for a tenth of the bar when there is a picture too.
    split = .1 if video else 1.
    tell = progress or (lambda share: None)
    if sound is not False:
        ears = Listener()
        try:
            _process([str(ffmpeg), "-nostdin", "-hide_banner", "-v", "error", "-progress", "pipe:2",
                      "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:a:0", "-vn",
                      # Late or missing sound stays on the picture's clock.
                      "-af", "aresample=" + str(RATE) + ":async=1:first_pts=0", "-ac", "1",
                      "-f", "s16le", "-c:a", "pcm_s16le", "pipe:1"], check, on_bytes=ears.take,
                     progress=lambda seconds: tell(split * min(1, seconds / duration)))
        except ValueError:
            check()       # a cancelled run stops here
            if sound:     # the file says it has sound: that is a real failure
                raise
        if ears.levels:
            result.update(has_sound=True, loud=loudness(ears.levels), beats=beats(ears.levels))
    if not video:
        return result
    kind, program = ocr.engine() if text else (None, "")
    result["text_state"] = "read" if kind else ("unavailable" if text else "off")
    log, start = TextLog(), 0.
    while start < duration - .01:
        length = min(SEGMENT, duration - start)
        lead = LEAD if start else 0
        with tempfile.TemporaryDirectory(prefix="imk-footage-") as name:
            folder = Path(name)
            seen = survey(ffmpeg, path, check, folder, start - lead, length + lead, text_every=TEXT_EVERY if kind else 0,
                          progress=lambda seconds: tell(split + (1 - split) * min(1, seconds / duration)))
            result["cuts"].extend(dict(at=round(c["seconds"], 3), score=round(c["score"], 3))
                                  for c in seen["cuts"] if c["seconds"] >= start)
            moved = movement(seen["samples"].read_bytes(), start - lead, seen["cuts"])[int(lead / BIN):]
            result["motion"].extend(moved[:math.ceil(length / BIN)])
            stills = [(at, still) for at, still in seen["stills"] if at >= start]
            if kind:
                try:
                    lines = ocr.read_stills(kind, program, folder, stills, _process, check)
                    for seconds, still in stills:
                        log.add(seconds, lines.get(still.name, []))
                except (ValueError, OSError):
                    check()
                    kind = None   # no language pack: the rest of the index is still good
                    result["text_state"] = "unavailable"
        start += length
    result["text"] = log.rows
    return result
