"""Limits for preview, render, record and stream jobs, read only from the plugin's Settings.

Each kind holds max seconds, max height, fps, MB and concurrent jobs. A Settings property
``limits_<kind>_<field>`` (a number as text) overrides the default; anything blank or not a
positive number keeps the default.
"""
from __future__ import annotations

KINDS = ("preview", "render", "record", "stream")
FIELDS = ("max_s", "max_h", "fps", "mb", "jobs")
DEFAULTS = {
    "preview": dict(max_s=600, max_h=1080, fps=30, mb=512, jobs=2),
    "render": dict(max_s=3600, max_h=2160, fps=60, mb=8192, jobs=1),
    "record": dict(max_s=3600, max_h=2160, fps=60, mb=16384, jobs=3),
    "stream": dict(max_s=43200, max_h=1080, fps=60, mb=0, jobs=1),
}
LABELS = dict(max_s="Max seconds", max_h="Max height (px)", fps="Max fps", mb="Max MB (0 = no limit)", jobs="Jobs at once")


def _prefs(api):
    try:
        from frontend.ui_web.plugin_host_api import prefs_plugin_get
        return prefs_plugin_get(api.plugin_id) or {}
    except Exception:
        return {}


def _number(value):
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def load(prefs=None) -> dict:
    """The limits in force: defaults with any valid Settings value laid over them."""
    prefs = prefs if isinstance(prefs, dict) else {}
    out = {}
    for kind in KINDS:
        row = dict(DEFAULTS[kind])
        for field in FIELDS:
            given = _number(prefs.get("limits_%s_%s" % (kind, field)))
            if given is not None and (given > 0 or field == "mb"):
                row[field] = given
        out[kind] = row
    return out


def check(kind, prefs=None, seconds=None, height=None, fps=None, mb=None, running=0) -> dict:
    """``{ok: True, limit}`` or ``{ok: False, code: "limit_exceeded", error, limit}`` for one job."""
    if kind not in KINDS:
        return dict(ok=False, code="invalid_arguments", error="Limit kind is one of " + ", ".join(KINDS) + ".")
    limit = load(prefs)[kind]
    over = []
    if seconds is not None and float(seconds) > limit["max_s"]:
        over.append("%g s is over the %s limit of %d s" % (float(seconds), kind, limit["max_s"]))
    if height is not None and int(height) > limit["max_h"]:
        over.append("%dp is over the %s limit of %dp" % (int(height), kind, limit["max_h"]))
    if fps is not None and float(fps) > limit["fps"]:
        over.append("%g fps is over the %s limit of %d fps" % (float(fps), kind, limit["fps"]))
    if mb is not None and limit["mb"] and float(mb) > limit["mb"]:
        over.append("%g MB is over the %s limit of %d MB" % (float(mb), kind, limit["mb"]))
    if running and int(running) >= limit["jobs"]:
        over.append("%d %s job(s) already running (limit %d)" % (int(running), kind, limit["jobs"]))
    if over:
        return dict(ok=False, code="limit_exceeded", limit=limit,
                    error="; ".join(over) + ". Raise it in Settings → Island Media Kit → Limits.")
    return dict(ok=True, limit=limit)


def settings_section() -> dict:
    """The plugin.json ``settings.sections`` entry (kept here so the defaults have one home)."""
    props = [dict(id="limits_%s_%s" % (kind, field), type="string", label="%s: %s" % (kind.capitalize(), LABELS[field]),
                  default=str(DEFAULTS[kind][field])) for kind in KINDS for field in FIELDS]
    return {"tab": "Island Media Kit", "id": "limits", "title": "Limits", "order": 20,
            "description": "Longest, largest and fastest preview, render, record and stream jobs this PC may run.",
            "properties": props}


def build(api, core) -> dict:
    def imk_limits_get() -> dict:
        """The preview, render, record and stream limits from Settings (max_s, max_h, fps, mb, jobs)."""
        return dict(ok=True, limits=load(_prefs(api)))
    core.limits_check = lambda kind, **job: check(kind, _prefs(api), **job)
    return {"imk_limits_get": imk_limits_get}
