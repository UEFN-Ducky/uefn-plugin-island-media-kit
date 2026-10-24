"""Glue between the studio packages (motion, music, capture, stream) and the kit's own actions.

- The panel draws motion frames: ``core.motion_rasterizer`` posts one frame request, the panel
  claims it (``imk_motion_frame_claim``), draws ``render(t)`` in a sandboxed iframe and hands
  back the RGBA pixels (``imk_motion_frame_put``).
- ``imk_motion_place`` renders a scene to mp4, keeps it as video media and puts it on the timeline.
- Music places its clips through the timeline's payload contract (``place_at``).
- Recordings land in the media library as linked originals (``core.store_recording``).
- Render, record and stream jobs are checked against the Settings limits first.
"""
from __future__ import annotations

import base64
import functools
import hashlib
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

FRAME_WAIT = 20.0
CHUNK = 8 * 1024 * 1024
NO_PANEL = dict(ok=False, code="no_rasterizer",
                error="Open the Island Media Kit panel (and keep its tab on screen) so it can draw the motion frames.")


class FrameBridge:
    """One frame request at a time between a backend render and the panel that draws it."""

    def __init__(self, notify=lambda: None, wait=FRAME_WAIT):
        self.cv = threading.Condition()
        self.want = None
        self.got = {}
        self.notify = notify
        self.wait = wait

    def rasterize(self, html, t, index, size):
        w, h = int(size[0]), int(size[1])
        job = dict(id=uuid.uuid4().hex, html=str(html), t=float(t), index=int(index), w=w, h=h)
        with self.cv:
            self.want = job
            self.cv.notify_all()
        self.notify()
        deadline = time.monotonic() + self.wait
        with self.cv:
            while job["id"] not in self.got:
                left = deadline - time.monotonic()
                if left <= 0:
                    if self.want is job:
                        self.want = None
                    raise RuntimeError("The Media Kit panel stopped drawing frames; keep its tab open.")
                self.cv.wait(left)
            return self.got.pop(job["id"])

    def claim(self):
        with self.cv:
            return dict(ok=True, job=dict(self.want) if self.want else None)

    def put(self, job_id, rgba_b64):
        with self.cv:
            job = self.want
        if not job or job["id"] != job_id:
            return dict(ok=False, code="not_found", error="That frame is no longer wanted.")
        try:
            raw = base64.b64decode(str(rgba_b64 or ""), validate=True)
        except ValueError:
            return dict(ok=False, code="invalid_arguments", error="Frame pixels must be base64.")
        if len(raw) != job["w"] * job["h"] * 4:
            return dict(ok=False, code="invalid_arguments", error="Frame must be %dx%d RGBA." % (job["w"], job["h"]))
        with self.cv:
            if self.want is job:
                self.want = None
            self.got[job_id] = raw
            self.cv.notify_all()
        return dict(ok=True)


def place_at(actions, core):
    """``(project_id, sequence_id, media_id, at, origin_id)`` placement over the payload contract."""
    def place(project_id="", sequence_id="", media_id="", at=0., origin_id=""):
        result = {}
        for _attempt in range(3):
            revision = (core.get_project(core.safe_id(project_id)) or {}).get("revision")
            result = actions["imk_timeline_place_media"](
                project_id=project_id, sequence_id=sequence_id, payload=dict(media_id=media_id, time=float(at or 0)),
                context={}, expected_revision=revision, origin_id=origin_id)
            if result.get("code") != "revision_conflict":
                break
        return result
    return place


def _preset_size(preset):
    found = re.fullmatch(r"(\d+)p(\d+)", str(preset or ""))
    return (int(found.group(1)), int(found.group(2))) if found else (None, None)


def build(api, core, actions) -> dict:
    def notify():
        try:
            from frontend.ui_web.verse_editor.panel_events import push_agent_event
            push_agent_event({"type": "imk_motion_frames"})
        except Exception:
            pass

    frames = FrameBridge(notify)
    core.motion_rasterizer = frames.rasterize

    def panel_visible():
        state = getattr(api, "panel_state", None)
        try:
            return bool(state and state().get("visible"))
        except Exception:
            return False

    def limited(name, judge):
        fn = actions[name]

        @functools.wraps(fn)
        def run(**kw):
            verdict = judge(**kw)
            return verdict if verdict and not verdict.get("ok") else fn(**kw)
        actions[name] = run

    def judge_render(project_id="", scene_id="", fps=30, **_):
        if not panel_visible():
            return NO_PANEL
        listed = actions["imk_motion_list"](project_id=project_id, scene_id=scene_id)
        if not listed.get("ok"):
            return listed
        info = listed["scenes"][0]
        return core.limits_check("render", seconds=info["duration"], height=info["size"][1], fps=int(fps or 30))

    def judge_record(fps=30, max_seconds=3600, **_):
        running = sum(1 for r in actions["imk_record_list"]().get("records", []) if r.get("running"))
        return core.limits_check("record", seconds=max_seconds, fps=fps, running=running)

    def judge_stream(preset="1080p30", **_):
        height, fps = _preset_size(preset)
        live = actions["imk_stream_status"]().get("state") not in (None, "offline", "stopped", "failed")
        return core.limits_check("stream", height=height, fps=fps, running=1 if live else 0)

    limited("imk_motion_render", judge_render)
    limited("imk_record_start", judge_record)
    limited("imk_stream_start", judge_stream)

    def store_recording(project_id="", path="", name=""):
        return actions["imk_media_link"](project_id=project_id, path=path)
    core.store_recording = store_recording

    def store_video(pid, raw, name, info):
        begun = actions["imk_asset_begin"](project_id=pid, name=name, mime="video/mp4", size=len(raw),
                                           sha256=hashlib.sha256(raw).hexdigest())
        if not begun.get("ok"):
            raise ValueError(begun.get("error") or "The video could not be stored.")
        aid = (begun.get("item") or {}).get("id") or begun.get("asset_id")
        for index in range(0, (len(raw) + CHUNK - 1) // CHUNK):
            part = raw[index * CHUNK:(index + 1) * CHUNK]
            put = actions["imk_asset_putchunk"](asset_id=aid, index=index, b64=base64.b64encode(part).decode("ascii"),
                                                sha256=hashlib.sha256(part).hexdigest())
            if not put.get("ok"):
                raise ValueError(put.get("error") or "The video could not be stored.")
        done = actions["imk_asset_commit"](asset_id=aid)
        if not done.get("ok"):
            raise ValueError(done.get("error") or "The video could not be stored.")
        mid, result = uuid.uuid4().hex[:12], {}
        fields = dict(asset_ref=aid, name=name, kind="video", duration=round(info["duration"], 3),
                      w=int(info["size"][0]), h=int(info["size"][1]), hue=280)
        for _attempt in range(3):
            revision = (core.get_project(pid) or {}).get("revision")
            result = actions["imk_media_put"](project_id=pid, media_id=mid, expected_revision=revision, fields=fields)
            if result.get("ok") or result.get("code") != "revision_conflict":
                break
        if not result.get("ok"):
            raise ValueError(result.get("error") or "The video could not be added to the project.")
        return mid

    def imk_motion_place(project_id="", scene_id="", sequence_id="", at=None, fps=30, origin_id=""):
        """Render a motion scene to mp4 and put it on the timeline as a video clip at `at` seconds
        (the start when empty). Needs the Island Media Kit panel open to draw the frames."""
        try:
            pid = core.safe_id(project_id)
            if not core.get_project(pid):
                return dict(ok=False, code="not_found", error="Open a project first.")
            listed = actions["imk_motion_list"](project_id=pid, scene_id=scene_id)
            if not listed.get("ok"):
                return listed
            info = listed["scenes"][0]
            folder = Path(tempfile.gettempdir()) / "imk-motion"
            folder.mkdir(parents=True, exist_ok=True)
            out = folder / ("%s-%s.mp4" % (core.safe_id(scene_id), uuid.uuid4().hex[:6]))
            made = actions["imk_motion_render"](project_id=pid, scene_id=scene_id, fps=fps, out_path=str(out))
            if not made.get("ok"):
                return made
            try:
                mid = store_video(pid, out.read_bytes(), "Motion - %s.mp4" % info["name"][:60], info)
            finally:
                out.unlink(missing_ok=True)
            placed = place_at(actions, core)(project_id=pid, sequence_id=sequence_id, media_id=mid,
                                              at=0. if at is None else float(at), origin_id=origin_id)
            if not placed.get("ok"):
                return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=None,
                            place_error=placed.get("error") or "Drag it onto the timeline from Media.")
            return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=True, revision=placed.get("revision"),
                        message="Motion clip placed at %gs." % (0. if at is None else float(at)))
        except ValueError as exc:
            return dict(ok=False, code="motion_place_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="motion_place_failed", error="The motion clip could not be placed.")

    def imk_motion_frame_claim():
        """The motion frame the backend is waiting for (scene html, t, size), for the panel to draw."""
        return frames.claim()

    def imk_motion_frame_put(job_id="", rgba_b64=""):
        """Hand back one drawn motion frame as base64 RGBA pixels (width x height x 4 bytes)."""
        return frames.put(job_id, rgba_b64)

    return dict(imk_motion_place=imk_motion_place, imk_motion_frame_claim=imk_motion_frame_claim,
                imk_motion_frame_put=imk_motion_frame_put)
