"""Code-made motion graphics: ``.motion.html`` scenes drawn by ``render(t)``.

``imk_motion_generate`` makes a scene from a template (or from HTML the agent wrote) and keeps it
in the project's data; ``imk_motion_edit`` changes its parameters, text or code and keeps the
scene valid; ``imk_motion_list`` lists them; ``imk_motion_render`` writes a frame-exact video
through ffmpeg. Scenes may not reach outside themselves (see ``scene``).
"""
from __future__ import annotations
import re
import tempfile
import time
import uuid
from pathlib import Path

from . import render as renderer
from . import scene, templates
from .scene import SceneError

DEFAULT_FPS = 30
MAX_SCENES = 200
KEYWORDS = (("story film", "story_film"), ("update video", "story_film"), ("update film", "story_film"), ("launch film", "story_film"),
            ("chapter", "chapter_card"), ("feature list", "feature_list"), ("split screen", "split_screen"), ("split-screen", "split_screen"),
            ("before and after", "before_after"), ("before/after", "before_after"), ("product card", "product_card"), ("tutorial", "tutorial_steps"),
            ("diagram", "diagram"), ("map route", "map_route"), ("podcast", "podcast"), ("end screen", "end_screen"), ("scorebug", "scorebug"),
            ("scoreboard", "scorebug"), ("stream alert", "stream_alert"), ("name tag", "name_tag"), ("big number", "big_number"), ("quote", "quote_card"),
            ("countdown", "countdown"), ("count down", "countdown"), ("lower third", "lower_third"),
            ("lower-third", "lower_third"), ("name bar", "lower_third"), ("kinetic", "kinetic_text"),
            ("lyric", "kinetic_text"), ("beat", "beat_pulse"), ("equalizer", "beat_pulse"),
            ("pulse", "beat_pulse"), ("logo", "logo_reveal"), ("reveal", "logo_reveal"),
            ("title", "title_card"), ("intro", "title_card"))


def pick_template(prompt):
    low = str(prompt or "").lower()
    return next((name for word, name in KEYWORDS if word in low), "title_card")


def _code(html):
    """The scene's code: the text itself, or what the .html file at that full path holds."""
    text = str(html or "")
    if "<" in text or not text.strip():
        return text
    path = Path(text.strip().strip('"'))
    if path.suffix.lower() not in (".html", ".htm") or not path.is_absolute() or not path.is_file():
        raise SceneError("html is the scene's code, or the full path of a .html file: there is none at %s." % str(path)[:200])
    if path.stat().st_size > scene.MAX_BYTES:
        raise SceneError("The scene is larger than %d KB." % (scene.MAX_BYTES // 1024))
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SceneError("%s is not a UTF-8 text file." % path.name)


def _scene_info(row, fps=DEFAULT_FPS):
    clock = scene.parse_scene(row["html"])
    params = row.get("params")
    if params:
        # A picture is up to 230,000 characters: say that it is there, not what is in it.
        params = {k: "(picture, %d KB)" % (len(v) // 1000) if isinstance(v, str) and v.startswith("data:image/") else v for k, v in params.items()}
    out = dict(id=row["id"], name=row["name"], template=row.get("template"), params=params,
               duration=clock["duration"], bpm=clock["bpm"], size=list(clock["size"]),
               frames=scene.frame_count(clock["duration"], fps), fps=fps, revision=row.get("revision", 1))
    sounds = templates.cues(row.get("template"), row.get("params"))
    return dict(out, cues=sounds) if sounds else out


class _Draw:
    """One scene's frames from ``core.motion_rasterizer(html, t, index, size)``; passes the frame
    times on to a rasterizer that has ``prepare(html, times, size)`` so it can batch."""

    def __init__(self, rasterizer, html, size):
        self.rasterizer, self.html, self.size = rasterizer, html, size

    def __call__(self, t, index):
        return self.rasterizer(self.html, t, index, self.size)

    def prepare(self, times):
        prepare = getattr(self.rasterizer, "prepare", None)
        if prepare:
            prepare(self.html, times, self.size)

    def close(self):
        getattr(self.rasterizer, "close", lambda: None)()


def build(api, core, actions=None):
    data = api.data

    def key(pid, sid=""):
        return "motion." + core.safe_id(pid) + "." + (core.safe_id(sid) if sid else "")

    def load(pid, sid):
        row = data.get(key(pid, sid))
        if not isinstance(row, dict) or "html" not in row:
            raise SceneError("That motion scene is not in this project.")
        return row

    def fail(code, exc):
        return dict(ok=False, code=code, error=str(exc))

    def imk_motion_generate(project_id="", prompt="", template="", params=None, html="", name="", fps=DEFAULT_FPS):
        """Make a motion scene (.motion.html: duration, bpm, size and a render(t) that draws one frame).
        template is one of title_card, lower_third, kinetic_text, countdown, beat_pulse, logo_reveal,
        chapter_card, feature_list, split_screen, before_after, product_card, tutorial_steps, diagram,
        map_route, podcast, end_screen, scorebug, stream_alert, name_tag, big_number, quote_card, or
        story_film: a whole narrated film from one line per scene (see the skill page story_film); its
        answer's cues say which sound belongs at which second. Chosen from prompt when empty. params
        overrides its own fields (imk_motion_list gives each template's fields; a picture may be the full
        path of a file), colors bg/bg2/fg/accent, duration, bpm and size. Templates marked overlay are placed with
        transparent=True. Or pass html you wrote, as text or as the full path of a .html file: it is
        checked and refused when it needs anything from outside (remote URLs, imports, network calls)."""
        try:
            if not isinstance(project_id, str) or not project_id:
                raise SceneError("Open a project first.")
            if len(data.items(key(project_id))) >= MAX_SCENES:
                raise SceneError("This project already has %d motion scenes." % MAX_SCENES)
            given = dict(params or {})
            if html:
                chosen, source = None, _code(html)
                checked = scene.validate_scene(source)
                if not checked["ok"]:
                    return dict(ok=False, code="invalid_scene", error="; ".join(checked["errors"]), errors=checked["errors"])
            else:
                chosen = template or pick_template(prompt)
                if "title" not in given and prompt and "title" in templates.SPECS.get(chosen, {}).get("defaults", {}):
                    given["title"] = re.sub(r"\s+", " ", str(prompt)).strip()[:templates.MAX_TEXT]
                source = templates.build_scene(chosen, given)
            sid = uuid.uuid4().hex[:10]
            label = str(name or "").strip()[:80] or (templates.SPECS[chosen]["label"] if chosen else "Motion scene")
            row = dict(id=sid, name=label, template=chosen, params=templates.resolve_params(chosen, given) if chosen else None,
                       html=source, revision=1, created=time.time())
            data.put(key(project_id, sid), row)
            return dict(ok=True, scene=_scene_info(row, int(fps or DEFAULT_FPS)))
        except SceneError as exc:
            return fail("motion_failed", exc)
        except Exception:
            return dict(ok=False, code="motion_failed", error="The motion scene could not be made.")

    def imk_motion_edit(project_id="", scene_id="", params=None, replace=None, html="", name="", fps=DEFAULT_FPS):
        """Change a motion scene. params re-builds a template scene with new values (only the keys you
        give change); replace=[{find, replace}] edits the scene's code in place (the scene then stops
        being a template); html swaps in a whole new scene (its code, or the full path of a .html file).
        The result is validated before it is kept."""
        try:
            row = load(project_id, scene_id)
            new = dict(row)
            if html:
                source, template, merged = _code(html), None, None
            else:
                source, template, merged = row["html"], row.get("template"), row.get("params")
            if params:
                if not template:
                    raise SceneError("Only template scenes take params; use replace to edit code.")
                merged = dict(merged or {})
                merged.update(params)
                source = templates.build_scene(template, merged)
                merged = templates.resolve_params(template, merged)
            for step in replace or []:
                find, repl = str((step or {}).get("find") or ""), str((step or {}).get("replace") or "")
                if not find or find not in source:
                    raise SceneError("Text to replace was not found: %r." % find[:40])
                source = source.replace(find, repl, 1)
                template, merged = None, None
            checked = scene.validate_scene(source)
            if not checked["ok"]:
                return dict(ok=False, code="invalid_scene", error="; ".join(checked["errors"]), errors=checked["errors"])
            new.update(html=source, template=template, params=merged, revision=int(row.get("revision", 1)) + 1)
            if name:
                new["name"] = str(name).strip()[:80] or row["name"]
            data.put(key(project_id, scene_id), new)
            return dict(ok=True, scene=_scene_info(new, int(fps or DEFAULT_FPS)))
        except SceneError as exc:
            return fail("motion_failed", exc)
        except Exception:
            return dict(ok=False, code="motion_failed", error="The motion scene could not be changed.")

    def imk_motion_list(project_id="", scene_id="", include_html=False, save_to=""):
        """List a project's motion scenes (or one, with its html when include_html), plus the templates.
        save_to: the full path of a .html file to write one scene's code to, for editing it there and
        giving the path back to imk_motion_edit(html=...)."""
        try:
            if save_to and not scene_id:
                raise SceneError("save_to writes one scene: name it with scene_id.")
            if scene_id:
                row = load(project_id, scene_id)
                out = dict(_scene_info(row))
                if include_html:
                    out["html"] = row["html"]
                if save_to:
                    path = Path(str(save_to))
                    if path.suffix.lower() not in (".html", ".htm") or not path.is_absolute() or not path.parent.is_dir():
                        raise SceneError("save_to must be the full path of a .html file in a folder that is there.")
                    path.write_text(row["html"], encoding="utf-8", newline="")
                    out["saved_to"] = str(path)
                return dict(ok=True, scenes=[out], templates=templates.describe())
            rows = sorted(data.items(key(project_id)).values(), key=lambda r: r.get("created", 0))
            return dict(ok=True, scenes=[_scene_info(r) for r in rows if isinstance(r, dict) and "html" in r],
                        templates=templates.describe())
        except SceneError as exc:
            return fail("motion_failed", exc)
        except Exception:
            return dict(ok=False, code="motion_failed", error="The motion scenes could not be listed.")

    def imk_motion_render(project_id="", scene_id="", fps=DEFAULT_FPS, out_path=""):
        """Render a motion scene to an mp4, frame for frame (duration x fps frames: 5 s at 30 fps is
        150). The panel draws the frames when it is on screen, headless Edge otherwise; needs ffmpeg."""
        try:
            row = load(project_id, scene_id)
            rasterizer = getattr(core, "motion_rasterizer", None)
            if not callable(rasterizer):
                return dict(ok=False, code="no_rasterizer", error="Open the Island Media Kit panel so it can draw the frames.")
            clock = scene.parse_scene(row["html"])
            ffmpeg = "ffmpeg"
            try:
                from backend.agent.video.ffmpeg_install import ensure_installed
                ffmpeg = str(ensure_installed()[0])
            except Exception:
                pass
            target = Path(out_path) if out_path else Path(tempfile.gettempdir()) / ("motion-" + row["id"] + ".mp4")
            draw = _Draw(rasterizer, row["html"], clock["size"])
            done = renderer.render_scene(dict(duration=clock["duration"], size=clock["size"]), draw, target,
                                         fps=int(fps or DEFAULT_FPS), ffmpeg=ffmpeg, on_progress=getattr(core, "motion_progress", None))
            return dict(ok=True, **done)
        except (SceneError, renderer.RenderError) as exc:
            return fail("motion_render_failed", exc)
        except Exception:
            return dict(ok=False, code="motion_render_failed", error="The motion scene could not be rendered.")

    return {"imk_motion_generate": imk_motion_generate, "imk_motion_edit": imk_motion_edit,
            "imk_motion_list": imk_motion_list, "imk_motion_render": imk_motion_render}
