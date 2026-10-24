"""A script becomes voice lines that start on bar lines (downbeats), so speech lands on the music."""
from __future__ import annotations
import re

from .score import beat_seconds, next_downbeat

WORDS_PER_SECOND = 2.6
GAP = .25
MAX_LINES = 60


def split_script(text):
    """Lines of a script: each non-empty line, and inside a line each sentence."""
    lines = []
    for raw in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        for part in re.split(r"(?<=[.!?])\s+", raw.strip()):
            if part.strip():
                lines.append(part.strip())
    if len(lines) > MAX_LINES:
        raise ValueError("A script holds at most %d lines." % MAX_LINES)
    return lines


def estimate_seconds(text):
    return max(.8, len(text.split()) / WORDS_PER_SECOND)


def plan_lines(script, bpm, beats_per_bar=4, start_bar=0, durations=None):
    """``[{text, at, bar, duration, end}]``: line one on bar ``start_bar``'s downbeat, each next line on the
    first downbeat after the previous one ends (plus a short gap). ``durations`` (seconds per line) replaces the
    words-per-second estimate when the audio is already spoken."""
    bar_seconds = beat_seconds(bpm) * beats_per_bar
    cursor, plan = max(0, int(start_bar)) * bar_seconds, []
    for i, text in enumerate(split_script(script)):
        at = next_downbeat(cursor, bpm, beats_per_bar)
        dur = float(durations[i]) if durations and i < len(durations) and durations[i] else estimate_seconds(text)
        plan.append(dict(text=text, at=round(at, 6), bar=int(round(at / bar_seconds)), duration=round(dur, 6), end=round(at + dur, 6)))
        cursor = at + dur + GAP
    return plan
