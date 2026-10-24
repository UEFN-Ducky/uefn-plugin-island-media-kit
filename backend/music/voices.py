"""Every voice Ducky can speak with: Windows voices, manifest voices, live voice lists, and every
plugin that registered a synthesizer (even one that lists no voices of its own)."""
from __future__ import annotations


def registered_tts_plugins():
    """Ids of every enabled plugin with a synthesizer registered in the plugin host."""
    try:
        from backend.uefn_plugins import host
    except ImportError:
        return []
    try:
        with host._LOCK:
            ids = sorted(host._TTS_SYNTHESIZERS)
        return [pid for pid in ids if host.is_plugin_enabled(pid)]
    except Exception:
        return []


def list_all_voices(base=None):
    """``base`` voices (the voice-over list) plus one default row per registered TTS plugin that has none,
    so a plugin with a synthesizer but no voice list still shows up (voice id ``plugin:<id>:``)."""
    if base is None:
        try:
            from ..media.voiceover import list_voices
            base = list_voices()
        except Exception:
            base = []
    rows, seen = [], set()
    for row in base:
        if row["id"] not in seen:
            seen.add(row["id"])
            rows.append(row)
    listed = {row.get("provider") for row in rows}
    for pid in registered_tts_plugins():
        if pid not in listed:
            rows.append(dict(id="plugin:%s:" % pid, label=pid + " (default voice)", provider=pid, lang=""))
    return rows
