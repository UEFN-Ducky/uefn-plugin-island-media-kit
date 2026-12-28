"""Speech: what is said in a video, word by word, with times against the source, and captions made from it."""
from __future__ import annotations

from . import captions, transcribe


def build(api, core, actions) -> dict:
    return dict(transcribe.build(api, core, actions), **captions.build(api, core, actions))
