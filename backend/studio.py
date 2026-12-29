"""Glue between the studio packages (motion, music, capture, stream) and the kit's own actions.

- Motion frames: while the panel is on screen ``core.motion_rasterizer`` posts a batch of frame
  requests, the panel claims it (``imk_motion_frame_claim``), draws ``render(t)`` in a sandboxed
  iframe and hands back each frame as a PNG (``imk_motion_frame_put``). With the panel hidden or
  closed an isolated headless Edge draws the same frames (``motion.headless``).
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

from .capture import library
from .limits import DEFAULTS
from .motion import headless
from .motion.film_crew import FilmCrew

FRAME_WAIT = 20.0
# A panel that counts as on screen but never picks a batch up (its tab hidden behind another,
# a minimized window) is given this long before headless Edge draws the render instead.
CLAIM_WAIT = 4.0
BATCH = 30
LONG = 300        # frames from which several hidden Edges beat the one panel
PLACE_WAIT = 100  # seconds one call may take: the app gives a tool up after two minutes
PLACES_KEPT = 20
CHUNK = 8 * 1024 * 1024
NO_PANEL = dict(ok=False, code="no_rasterizer",
                error="Motion frames need Microsoft Edge, or the Island Media Kit panel open on screen.")


class PanelIdle(RuntimeError):
    """The panel was asked for a batch of frames and never picked it up."""


class FrameBridge:
    """Frame requests between a backend render and the panel that draws them.

    A render that calls ``prepare(html, times, size)`` first gets its frames in batches: one job
    asks for up to ``batch`` frames (``frames: [{id, index, t}]``) and the panel puts each one back
    as PNG (or raw RGBA) under its frame id ``<job>:<index>``. Without prepare a job is one frame.
    A job nobody claims within ``claim_wait`` raises PanelIdle; ``drawn`` counts the frames the
    panel has put since the last prepare.
    """

    def __init__(self, notify=lambda: None, wait=FRAME_WAIT, batch=BATCH, claim_wait=CLAIM_WAIT):
        self.cv = threading.Condition()
        self.want = None      # the job the panel should draw
        self.pending = set()  # its frame indexes not yet put
        self.got = {}         # index -> frame bytes, for the current render
        self.plan = None      # (html, times, size) from prepare
        self.claimed = False  # the panel has picked up the current job
        self.posted_at = 0.
        self.drawn = 0
        self.notify, self.wait, self.batch, self.claim_wait = notify, wait, batch, claim_wait

    def prepare(self, html, times, size):
        with self.cv:
            self.plan = (str(html), list(times), (int(size[0]), int(size[1])))
            self.got.clear()
            self.drawn = 0

    def __call__(self, html, t, index, size):
        return self.rasterize(html, t, index, size)

    def rasterize(self, html, t, index, size):
        w, h = int(size[0]), int(size[1])
        deadline = time.monotonic() + self.wait
        with self.cv:
            if index not in self.got and not (self.want and index in self.pending):
                frames = [(int(index), float(t))]
                if self.plan and self.plan[0] == str(html) and self.plan[2] == (w, h):
                    times = self.plan[1]
                    frames += [(i, times[i]) for i in range(int(index) + 1, min(int(index) + self.batch, len(times)))]
                jid = uuid.uuid4().hex
                self.want = dict(id=jid, html=str(html), w=w, h=h, index=int(index), t=float(t),
                                 frames=[dict(id="%s:%d" % (jid, i), index=i, t=ft) for i, ft in frames])
                self.pending = {i for i, _ in frames}
                self.claimed, self.posted_at = False, time.monotonic()
                self.cv.notify_all()
                posted = True
            else:
                posted = False
        if posted:
            self.notify()
        with self.cv:
            while index not in self.got:
                now = time.monotonic()
                if self.want is not None and not self.claimed and now - self.posted_at >= self.claim_wait:
                    self.want, self.pending = None, set()
                    raise PanelIdle("The Media Kit panel did not pick up the motion frames.")
                left = deadline - now
                if left <= 0:
                    self.want, self.pending = None, set()
                    raise RuntimeError("The Media Kit panel stopped drawing frames; keep its tab open.")
                self.cv.wait(left if self.claimed else min(left, max(.05, self.posted_at + self.claim_wait - now)))
            return self.got.pop(index)

    def claim(self):
        with self.cv:
            if self.want:
                self.claimed = True
            return dict(ok=True, job=dict(self.want) if self.want else None)

    def put(self, job_id, rgba_b64):
        jid, _, at = str(job_id).partition(":")
        with self.cv:
            job = self.want
        if not job or job["id"] != jid:
            return dict(ok=False, code="not_found", error="That frame is no longer wanted.")
        index = int(at) if at.isdigit() else job["index"]
        if index not in self.pending:
            return dict(ok=False, code="not_found", error="That frame is no longer wanted.")
        try:
            raw = base64.b64decode(str(rgba_b64 or ""), validate=True)
        except ValueError:
            return dict(ok=False, code="invalid_arguments", error="Frame must be base64.")
        from .motion.render import png_size
        if png_size(raw) != (job["w"], job["h"]) and len(raw) != job["w"] * job["h"] * 4:
            return dict(ok=False, code="invalid_arguments",
                        error="Frame must be a %dx%d PNG or RGBA." % (job["w"], job["h"]))
        with self.cv:
            if self.want is job:
                self.claimed = True
                self.drawn += 1
                self.pending.discard(index)
                self.got[index] = raw
                if not self.pending:
                    self.want = None
            self.cv.notify_all()
        return dict(ok=True)


class Rasterizer:
    """The panel draws while it is on screen; otherwise headless Edge does. Chosen once per render,
    except that a panel which counts as visible but never picks up the first batch (drew nothing
    this render) hands the whole render to headless Edge instead of failing after FRAME_WAIT.
    A long render goes to Edge at once when it is ``installed``."""

    def __init__(self, panel, headless, visible, installed=lambda: False):
        self.panel, self.headless, self.visible, self.installed = panel, headless, visible, installed
        self.use = None
        self.plan = None

    def pick(self):
        return self.panel if self.visible() else self.headless

    def prepare(self, html, times, size):
        self.plan = (html, list(times), size)
        self.use = self.headless if len(self.plan[1]) >= LONG and self.installed() else self.pick()
        self.use.prepare(html, times, size)

    def close(self):
        """The render is over, done or not."""
        getattr(self.headless, "close", lambda: None)()

    def __call__(self, html, t, index, size):
        use = self.use or self.pick()
        try:
            return use(html, t, index, size)
        except PanelIdle:
            if use is not self.panel or getattr(self.panel, "drawn", 0):
                raise RuntimeError("The Media Kit panel stopped drawing frames; keep its tab open.")
            self.use = self.headless
            if self.plan:
                self.headless.prepare(*self.plan)
            return self.headless(html, t, index, size)


def place_at(actions, core):
    """``(project_id, sequence_id, media_id, at, origin_id)`` placement over the payload contract."""
    def place(project_id="", sequence_id="", media_id="", at=0., origin_id="", track=""):
        result = {}
        payload = dict(media_id=media_id, time=float(at or 0))
        if track:
            payload["track"] = str(track)
        for _attempt in range(3):
            revision = (core.get_project(core.safe_id(project_id)) or {}).get("revision")
            result = actions["imk_timeline_place_media"](
                project_id=project_id, sequence_id=sequence_id, payload=dict(payload),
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

    def panel_visible():
        state = getattr(api, "panel_state", None)
        try:
            return bool(state and state().get("visible"))
        except Exception:
            return False

    core.motion_rasterizer = Rasterizer(frames, headless.HeadlessRasterizer(crew=FilmCrew), panel_visible, headless.available)
    drawing = {}  # the render that has its turn: scene_id, done, frames
    core.motion_progress = lambda done, total: drawing.update(done=done, frames=total)

    def limited(name, judge):
        fn = actions[name]

        @functools.wraps(fn)
        def run(**kw):
            verdict = judge(**kw)
            return verdict if verdict and not verdict.get("ok") else fn(**kw)
        actions[name] = run

    def judge_render(project_id="", scene_id="", fps=30, **_):
        if not panel_visible() and not headless.available():
            return NO_PANEL
        listed = actions["imk_motion_list"](project_id=project_id, scene_id=scene_id)
        if not listed.get("ok"):
            return listed
        info = listed["scenes"][0]
        return core.limits_check("render", seconds=info["duration"], height=info["size"][1], fps=int(fps or 30))

    def judge_record(fps=None, max_seconds=None, **_):
        running = sum(1 for r in actions["imk_record_list"]().get("records", []) if r.get("running"))
        use = library.resolve(fps=fps, max_seconds=max_seconds)
        seconds = use["max_seconds"]
        if seconds == 0:  # until stopped: fine unless the person set a limit of their own
            allowed = core.limits_check("record")["limit"]["max_s"]
            if allowed != DEFAULTS["record"]["max_s"]:
                return dict(ok=False, code="limit_exceeded", error="Recordings are limited to %d s in Settings → "
                            "Island Media Kit → Limits; choose a length up to that." % allowed)
            seconds = None
        return core.limits_check("record", seconds=seconds, fps=use["fps"], running=running)

    def judge_stream(preset="1080p30", **_):
        height, fps = _preset_size(preset)
        live = actions["imk_stream_status"]().get("state") not in (None, "offline", "stopped", "failed")
        return core.limits_check("stream", height=height, fps=fps, running=1 if live else 0)

    limited("imk_motion_render", judge_render)
    limited("imk_record_start", judge_record)
    limited("imk_stream_start", judge_stream)

    # ponytail: one motion render at a time (the rasterizers hold one render's frames); a
    # rasterizer per render would let them run side by side if that ever matters.
    render_lock, render_one = threading.Lock(), actions["imk_motion_render"]

    @functools.wraps(render_one)
    def render_in_turn(**kw):
        with render_lock:
            drawing.update(scene_id=kw.get("scene_id"), done=0, frames=0)
            try:
                return render_one(**kw)
            finally:
                drawing.clear()
    actions["imk_motion_render"] = render_in_turn

    def store_recording(project_id="", path="", name=""):
        return actions["imk_media_link"](project_id=project_id, path=path)
    core.store_recording = store_recording
    core.recordings["recover_soon"]()  # takes a crash or restart left; nothing to do is the usual case

    def store_video(pid, raw, name, info, mime="video/mp4"):
        begun = actions["imk_asset_begin"](project_id=pid, name=name, mime=mime, size=len(raw),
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

    places, places_lock = {}, threading.Lock()

    def imk_motion_place(project_id="", scene_id="", sequence_id="", at=None, fps=30, origin_id="", track="", transparent=False,
                         job_id="", wait_seconds=PLACE_WAIT, clip_id=""):
        """Render a motion scene and put it on the timeline as a video clip at `at` seconds (the start
        when empty), on the main track or on lane `track` ("__top" makes a new lane above the others).
        transparent=True renders a VP9 WebM with alpha: whatever the scene leaves clear shows the lanes
        beneath, so the scene is an overlay (titles, stickers, particles, a lower third, a custom
        animation over gameplay). The panel may be hidden: headless Edge draws the frames then.
        clip_id: a clip that already shows this scene. It gets the new picture and keeps its place, length,
        effects and animation, so one changed scene is swapped without touching the rest of the video.
        A long scene answers status "running" with a job_id after wait_seconds (at most 100): it goes on
        by itself, so call again with only that job_id and never place it a second time."""
        try:
            patience = min(PLACE_WAIT, max(0., float(wait_seconds)))
        except (TypeError, ValueError):
            return dict(ok=False, code="invalid_arguments", error="wait_seconds must be a number from 0 to %d." % PLACE_WAIT)
        with places_lock:
            job = places.get(str(job_id)) if job_id else None
            if job_id and not job:
                return dict(ok=False, code="not_found", error="That job is not known any more. Look at the timeline before you place the scene again.")
            if not job:
                for old in [k for k, v in places.items() if v["over"].is_set()][:max(0, len(places) + 1 - PLACES_KEPT)]:
                    places.pop(old)
                job = places[uuid.uuid4().hex[:12]] = dict(over=threading.Event(), scene_id=scene_id, result=None)
                job["id"] = next(k for k, v in places.items() if v is job)

                def work():
                    try:
                        job["result"] = place_scene(project_id, scene_id, sequence_id, at, fps, origin_id, track, transparent, clip_id)
                    finally:
                        job["over"].set()
                threading.Thread(target=work, name="imk-motion-place", daemon=True).start()
        if job["over"].wait(patience):
            return job["result"] or dict(ok=False, code="motion_place_failed", error="The motion clip could not be placed.")
        seen = dict(drawing)
        done, total = (seen.get("done", 0), seen.get("frames", 0)) if seen.get("scene_id") == job["scene_id"] else (0, 0)
        return dict(ok=True, status="running", job_id=job["id"], placed=None, frames_done=done, frames=total,
                    message="%s Call imk_motion_place again with only job_id=%s." % ("%d of %d frames are drawn." % (done, total) if total else "Waiting for its turn.", job["id"]))

    def place_scene(project_id, scene_id, sequence_id, at, fps, origin_id, track, transparent, clip_id=""):
        transparent = transparent is True or str(transparent).strip().lower() in ("true", "1", "yes")
        try:
            pid = core.safe_id(project_id)
            if not core.get_project(pid):
                return dict(ok=False, code="not_found", error="Open a project first.")
            if clip_id and not find_track(core.get_project(pid), clip_id):
                return dict(ok=False, code="not_found", error="That clip is not in this project.")
            listed = actions["imk_motion_list"](project_id=pid, scene_id=scene_id)
            if not listed.get("ok"):
                return listed
            info = listed["scenes"][0]
            folder = Path(tempfile.gettempdir()) / "imk-motion"
            folder.mkdir(parents=True, exist_ok=True)
            ext = "webm" if transparent else "mp4"
            out = folder / ("%s-%s.%s" % (core.safe_id(scene_id), uuid.uuid4().hex[:6], ext))
            made = actions["imk_motion_render"](project_id=pid, scene_id=scene_id, fps=fps, out_path=str(out))
            if not made.get("ok"):
                return made
            try:
                mid = store_video(pid, out.read_bytes(), "Motion - %s.%s" % (info["name"][:60], ext), info, mime="video/" + ext)
            finally:
                out.unlink(missing_ok=True)
            # Probe the stored mp4 so it carries its fps and codec; MP4 and MOV exports need them.
            for _attempt in range(3):
                probed = actions["imk_media_probe"](project_id=pid, media_id=mid,
                                                    expected_revision=(core.get_project(pid) or {}).get("revision"))
                if probed.get("code") != "revision_conflict":
                    break
            probe_error = None if probed.get("ok") else (probed.get("error") or probed.get("code") or "not probed")
            if clip_id:
                for _attempt in range(3):
                    swapped = actions["imk_edit_ops"](project_id=pid, sequence_id=sequence_id, action="replace", origin_id=origin_id,
                                                      payload={"clip_id": clip_id, "media_id": mid, "in": 0},
                                                      expected_revision=(core.get_project(pid) or {}).get("revision"))
                    if swapped.get("code") != "revision_conflict":
                        break
                if not swapped.get("ok"):
                    return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=None, probe_error=probe_error,
                                place_error=swapped.get("error") or "The clip could not be swapped.")
                return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=True, replaced=clip_id, probe_error=probe_error,
                            revision=swapped.get("revision"), transparent=transparent, message="The clip shows the new picture.")
            placed = place_at(actions, core)(project_id=pid, sequence_id=sequence_id, media_id=mid,
                                              at=0. if at is None else float(at), origin_id=origin_id, track=track)
            if not placed.get("ok"):
                return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=None, probe_error=probe_error,
                            place_error=placed.get("error") or "Drag it onto the timeline from Media.")
            return dict(ok=True, media_id=mid, frames=made.get("frames"), placed=True, revision=placed.get("revision"),
                        transparent=transparent, probe_error=probe_error,
                        message="Motion clip placed at %gs%s." % (0. if at is None else float(at), " as a transparent overlay" if transparent else ""))
        except ValueError as exc:
            return dict(ok=False, code="motion_place_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="motion_place_failed", error="The motion clip could not be placed.")

    def find_track(item, clip_id):
        video = (item or {}).get("video") or {}
        for clips in [video.get("clips") or []] + [q.get("clips") or [] for q in video.get("seqs") or []]:
            for clip in clips:
                if clip.get("id") == clip_id:
                    return clip.get("track")
        return None

    def imk_timeline_batch(project_id="", sequence_id="", steps=None, origin_id=""):
        """Several timeline edits in one call, applied in order: steps=[{action, payload, context}] with
        the actions of imk_timeline_apply (place_media, place_text, clip_patch, effect, transition, move,
        delete...). In a payload "$N" is the first clip step N made (0-based) and "$N.track" its lane, so a
        step can patch a clip placed earlier or stack on its lane. Stops at the first failing step. Returns
        only ok, revision and made (clip ids per step); read the result with imk_timeline_get."""
        # ponytail: one undo entry per step; a single-transaction batch belongs in the edit registry.
        if not isinstance(steps, list) or not 1 <= len(steps) <= 200:
            return dict(ok=False, code="invalid_arguments", error="steps must be a list of 1 to 200 edits.")
        pid = core.safe_id(project_id)
        made, tracks, revision = [], {}, None

        def ref(value):
            if isinstance(value, str) and value.startswith("$"):
                head, _, field = value[1:].partition(".")
                if head.isdigit() and int(head) < len(made) and made[int(head)]:
                    clip = made[int(head)][0]
                    return tracks.get(clip) if field == "track" else clip
            if isinstance(value, dict):
                return {k: ref(v) for k, v in value.items()}
            if isinstance(value, list):
                return [ref(v) for v in value]
            return value

        for index, step in enumerate(steps):
            if not isinstance(step, dict):
                return dict(ok=False, code="invalid_arguments", made=made, revision=revision,
                            failed=dict(step=index, error="Each step is an object {action, payload, context}."))
            result = {}
            for _attempt in range(3):
                result = actions["imk_timeline_apply"](
                    project_id=pid, sequence_id=sequence_id, action=step.get("action", ""),
                    payload=ref(step.get("payload") or {}), context=ref(step.get("context") or {}),
                    expected_revision=(core.get_project(pid) or {}).get("revision"), origin_id=origin_id)
                if result.get("code") != "revision_conflict":
                    break
            if not result.get("ok"):
                return dict(ok=False, code=result.get("code") or "invalid_edit", made=made, revision=revision,
                            failed=dict(step=index, error=result.get("error")))
            ids = list(result.get("selection") or []) if step.get("action") in ("place_media", "place_text", "duplicate") else []
            for clip in ids:
                tracks[clip] = find_track(result.get("item"), clip)
            made.append(ids)
            revision = result.get("revision")
        return dict(ok=True, revision=revision, made=made, tracks=tracks)

    def imk_motion_frame_claim():
        """The batch of motion frames the backend is waiting for (scene html, size, frames), for the panel to draw."""
        return frames.claim()

    def imk_motion_frame_put(job_id="", rgba_b64=""):
        """Hand back one drawn motion frame under its frame id: a base64 PNG, or raw RGBA (width x height x 4)."""
        return frames.put(job_id, rgba_b64)

    return dict(imk_motion_place=imk_motion_place, imk_motion_frame_claim=imk_motion_frame_claim,
                imk_motion_frame_put=imk_motion_frame_put, imk_timeline_batch=imk_timeline_batch,
                **library.build(api, core, actions))
