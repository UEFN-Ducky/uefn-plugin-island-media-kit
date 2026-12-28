"""Preview copies the playhead can jump around in.

A player shows a moment by decoding everything since the key frame before it. Copies made before 0.2.2 have one key
frame for the whole film when an NVIDIA card made them, and one every eight seconds or so from other encoders: each
move of the playhead took up to seconds. Such a copy is written again beside the old one, on this PC only and one at
a time. The records, the hashes and the team's bytes stay those of the old copy."""
from __future__ import annotations

import threading
from pathlib import Path

GAP = 2.5  # seconds without a key frame from which on a copy counts as slow


def key_gap(rows):
    """The longest stretch without a key frame, from ffprobe's "seconds,flags" packet lines."""
    keys, last = [], 0.
    for row in rows:
        at, _, flags = row.partition(",")
        try:
            at = float(at)
        except ValueError:
            continue
        last = max(last, at)
        if "K" in flags:
            keys.append(at)
    marks = sorted(keys) + [last]
    return max((b - a for a, b in zip(marks, marks[1:])), default=0.)


class QuickCopies:
    """probe(path) -> packet lines of its first minute; encode(path, target) writes the new copy or raises."""

    def __init__(self, probe, encode):
        self.probe, self.encode = probe, encode
        self.state, self.todo, self.lock, self.running = {}, [], threading.Lock(), False

    @staticmethod
    def beside(path):
        return path.with_name(path.stem + "_quick" + path.suffix)

    def get(self, path, start=False):
        """(file to play, whether asking again later can give a better one). start: check and repair it if needed."""
        try:
            if path.suffix != ".mp4":  # VP9 copies always had a key frame every two seconds
                return path, False
            made, better = path.stat().st_mtime_ns, self.beside(path)
            try:
                if better.stat().st_size and better.stat().st_mtime_ns >= made:
                    return better, False
            except OSError:
                pass
        except OSError:
            return path, False
        key = (str(path), made)
        with self.lock:
            known = self.state.get(key)
            if known is None and start:
                self.state[key] = known = "waiting"
                self.todo.append(key)
                if not self.running:
                    self.running = True
                    threading.Thread(target=self._work, name="imk-quick-copies", daemon=True).start()
        return path, known in (None, "waiting")

    def good(self, path):
        """A copy just made with enough key frames needs no look."""
        with self.lock:
            self.state[(str(path), path.stat().st_mtime_ns)] = "good"

    def _work(self):
        while True:
            with self.lock:
                if not self.todo:
                    self.running = False
                    return
                key = self.todo.pop(0)
            path, done = Path(key[0]), "good"
            try:
                if key_gap(self.probe(path)) > GAP:
                    self.encode(path, self.beside(path))
            except Exception:
                done = "failed"  # the old copy keeps playing, only slower to jump
            with self.lock:
                self.state[key] = done
