"""Delivery: what each place accepts and the output presets that fit it."""
from __future__ import annotations

from copy import deepcopy

from . import platforms, presets
from .fit import Fits, managed_tools
from .rows import clean

_LIVE = []


def build(api, core, actions) -> dict:
    while _LIVE:  # a reload leaves no encode of the old copy running
        _LIVE.pop().stop()
    fits = Fits(core.data, actions, managed_tools)
    _LIVE.append(fits)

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

    def imk_delivery_rows(project_id: str = "", rows: list | None = None, jobs: dict | None = None) -> dict:
        """The deliveries chosen for a project: rows = [{place, sequence_id, kind: mp4|prores|webm, resolution, fps?, video_bitrate?}]; fps and video_bitrate are for mp4. Leave rows out to read them, pass them to replace the list. jobs is kept by the panel."""
        def run():
            if not project_id:
                raise ValueError("project_id is needed.")
            key = "delivery." + core.safe_id(project_id)
            if rows is not None:
                core.data.put(key, clean(rows, jobs))
            stored = core.data.get(key) or {}
            return dict(ok=True, rows=stored.get("rows", []), jobs=stored.get("jobs", {}))
        return guard(run)

    def imk_delivery_fit(job_id: str = "", fps: int = 0, video_bitrate: int = 0, filename: str = "") -> dict:
        """Write a finished MP4 export again at fps (24, 25, 30, 50, 60) and/or video_bitrate (bits a second) into the export folder; 0 keeps the export's own. Runs in the background: read it with imk_delivery_fit_get."""
        return guard(lambda: dict(ok=True, item=fits.start(core.safe_id(job_id), fps, video_bitrate, filename)))

    def imk_delivery_fit_get(fit_id: str = "", cancel: bool = False) -> dict:
        """State, progress, path and measured size of a file made by imk_delivery_fit; cancel=true stops it."""
        item = fits.cancel(fit_id) if cancel else fits.show(fit_id)
        return dict(ok=True, item=item) if item else dict(ok=False, code="not_found", error="This file is not being made.")

    return dict(imk_delivery_fit=imk_delivery_fit, imk_delivery_fit_get=imk_delivery_fit_get,
                imk_delivery_rows=imk_delivery_rows, imk_delivery_places=imk_delivery_places, imk_delivery_presets=imk_delivery_presets,
                imk_delivery_check=imk_delivery_check, imk_delivery_size=imk_delivery_size)
