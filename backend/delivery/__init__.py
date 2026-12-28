"""Delivery: what each place accepts, the files made for it, their checks and the folder to hand over."""
from __future__ import annotations

from copy import deepcopy

from . import platforms, presets
from .batch import Batches
from .rows import clean, clean_texts

_LIVE = []


def build(api, core, actions) -> dict:
    while _LIVE:  # a reload leaves no work of the old copy running
        _LIVE.pop().close()
    batches = Batches(api, core, actions)
    _LIVE.append(batches)

    def guard(fn):
        try:
            return fn()
        except (ValueError, TypeError) as error:
            return dict(ok=False, code="invalid_arguments", error=str(error))

    def imk_delivery_places(place: str = "") -> dict:
        """Rules per place (YouTube, Shorts, TikTok, Steam, Kick, Fortnite Discover, ...), each with its source link and check date. confirmed=false: read the source before relying on it. Empty place lists all."""
        return guard(lambda: dict(ok=True, places=[platforms.get(place)] if place else deepcopy(list(platforms.PLACES.values())),
                                  conflicts=deepcopy(platforms.CONFLICTS), artwork=deepcopy(platforms.ARTWORK)))

    def imk_delivery_presets(preset: str = "") -> dict:
        """Output presets (size, format, codecs). exportable=false: the exporter cannot make that file yet. Empty preset lists all."""
        return guard(lambda: dict(ok=True, presets=[presets.get(preset)] if preset else presets.listing()))

    def imk_delivery_check(place: str = "", facts: dict | None = None) -> dict:
        """Compare measured values (width, height, duration, fps, bytes, container, video_codec, ...) with a place's rules. Values left out come back as review, never as passed."""
        return guard(lambda: platforms.check(place, facts))

    def imk_delivery_size(max_bytes: float = 0, seconds: float = 0, audio_bitrate: float = 160000,
                          width: int = 1920, height: int = 1080, fps: float = 30) -> dict:
        """Estimated video bitrate that keeps a file under max_bytes, with the longest cut that still looks good when it does not fit."""
        return guard(lambda: presets.size_budget(max_bytes, seconds, audio_bitrate, width, height, fps))

    def imk_delivery_rows(project_id: str = "", rows: list | None = None, texts: dict | None = None) -> dict:
        """The deliveries chosen for a project: rows = [{place, sequence_id, kind: mp4|prores|webm, resolution, fps?, video_bitrate?}]; fps 1 to 240 (not for prores) and video_bitrate in bits a second (mp4) go straight into the export; 0 or left out keeps the video's own rate and the best quality. texts = {title, description, tags} goes with every post. What is left out stays; what is given replaces the old."""
        def run():
            if not project_id:
                raise ValueError("project_id is needed.")
            key = "delivery." + core.safe_id(project_id)
            stored = core.data.get(key) or {}
            kept = dict(rows=stored.get("rows", []), texts=stored.get("texts", {}))
            if rows is not None or texts is not None:
                kept = dict(rows=kept["rows"] if rows is None else clean(rows), texts=kept["texts"] if texts is None else clean_texts(texts))
                core.data.put(key, kept)
            return dict(ok=True, **kept)
        return guard(run)

    def imk_delivery_export(project_id: str = "", places: list | None = None, render_contexts: dict | None = None) -> dict:
        """Make the files of the chosen places (empty = every row of imk_delivery_rows) in the background: video, cover, captions, text, checks and a checklist in one folder per place. Name one place to run only that one again. Follow it with imk_delivery_status. Nothing is posted."""
        return guard(lambda: dict(ok=True, **batches.export(core.safe_id(project_id), places, render_contexts)))

    def imk_delivery_status(project_id: str = "") -> dict:
        """Each place's state (queued, rendering, finishing, checking, succeeded, failed, cancelled), progress, file, error and findings; t is the second on the timeline a finding is about. stale=true: the video changed since."""
        return guard(lambda: dict(ok=True, **batches.status(core.safe_id(project_id))))

    def imk_delivery_stop(project_id: str = "", place: str = "") -> dict:
        """Stop one place, or every place when none is named. Finished files stay."""
        return guard(lambda: dict(ok=True, **batches.stop(core.safe_id(project_id), place)))

    return dict(imk_delivery_export=imk_delivery_export, imk_delivery_status=imk_delivery_status, imk_delivery_stop=imk_delivery_stop,
                imk_delivery_rows=imk_delivery_rows, imk_delivery_places=imk_delivery_places, imk_delivery_presets=imk_delivery_presets,
                imk_delivery_check=imk_delivery_check, imk_delivery_size=imk_delivery_size)
