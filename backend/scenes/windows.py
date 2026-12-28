"""One chosen window as a scene source, always through the binding Capture resolves: never by title alone."""
from __future__ import annotations


def choices() -> list[dict]:
    return []


def open(target, fps):
    raise ValueError("Streaming one window is not available here.")
