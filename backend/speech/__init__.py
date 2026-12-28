"""Speech: what is said in a video, word by word, with times against the source."""
from __future__ import annotations

from . import transcribe


def build(api, core, actions) -> dict:
    return dict(transcribe.build(api, core, actions))
