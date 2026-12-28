"""Live scenes: what is on the picture, switched while the stream runs; optional control of a local OBS."""
from __future__ import annotations

import glob
import re
import subprocess
import sys

try:
    from ..stream import engine, inputs, program
except ImportError:
    from stream import engine, inputs, program
from . import compose, obs


def cameras() -> list[dict]:
    """The cameras of this PC: [{device, label}]."""
    if sys.platform.startswith("linux"):
        return [dict(device=p, label=p) for p in sorted(glob.glob("/dev/video*"))]
    kind = ["-f", "avfoundation", "-list_devices", "true", "-i", ""] if sys.platform == "darwin" else \
        ["-list_devices", "true", "-f", "dshow", "-i", "dummy"]
    try:
        text = subprocess.run([engine.find_ffmpeg(), "-hide_banner", *kind], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=15, creationflags=engine.NO_WINDOW).stderr
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return []
    return parse_cameras(text, sys.platform == "darwin")


def parse_cameras(text, mac=False) -> list[dict]:
    if mac:
        text = text.split("audio devices")[0]
        found = [n for n in re.findall(r"\] \[\d+\] (.+)", text) if not n.startswith("Capture screen")]
    else:
        found = re.findall(r'"([^"]+)" \((?:video|none)[^)]*\)', text)
    return [dict(device=n.strip(), label=n.strip()) for n in dict.fromkeys(found)]


def build(api, core, actions=None) -> dict:
    def fail(code, text):
        return dict(ok=False, code=code, error=str(text))

    def imk_scene_list() -> dict:
        """List the live scenes with their sources, which one viewers see now, and whether privacy is on."""
        show = program.current()
        info = show.info() if show else {}
        return dict(ok=True, scenes=compose.scenes(core), current=info.get("scene", ""), running=bool(show),
                    privacy=info.get("privacy", ""), kinds=list(compose.KINDS), source_kinds=list(compose.SOURCES))

    def imk_scene_save(scene=None, position=None) -> dict:
        """Add a scene, or change the one with the same id. scene: {id?, name, kind: live | start | break |
        end | privacy, color, sources: [...], levels: {sound id: {mute, gain_db}}}. Sources are drawn
        bottom to top; each has kind: window | screen | camera | picture | video | text | browser, x, y, w,
        h as parts of the picture (0..1), opacity, on, fit: contain | cover | stretch, mirror. window needs
        window, camera device, picture and video path; text has text ({countdown} counts down countdown_s
        seconds), size, color, align, box; browser has url and stays off, without network, until on and
        network are true. A privacy scene holds only pictures, videos and text."""
        try:
            made = compose.clean_scene(scene)
            rows = compose.scenes(core)
            if any(r["id"] != made["id"] and r["name"].lower() == made["name"].lower() for r in rows):
                raise ValueError("There is already a scene with that name.")
            at = next((i for i, r in enumerate(rows) if r["id"] == made["id"]), None)
            if at is None:
                if len(rows) >= 50:
                    raise ValueError("There is room for 50 scenes.")
                rows.append(made)
                at = len(rows) - 1
            rows[at] = made
            if position is not None:
                rows.insert(max(0, min(len(rows) - 1, int(position))), rows.pop(at))
        except (TypeError, ValueError) as exc:
            return fail("invalid_arguments", exc)
        core.data.put(compose.DOC, rows)
        return dict(ok=True, scene=made, scenes=rows)

    def imk_scene_delete(name: str = "") -> dict:
        """Delete a live scene by name or id. The scene viewers see now cannot be deleted."""
        try:
            row = compose.find(core, name)
        except ValueError as exc:
            return fail("not_found", exc)
        show = program.current()
        if show and show.scene == row["name"] and not show.privacy:
            return fail("in_use", "Viewers see this scene now; switch first.")
        rows = [r for r in compose.scenes(core) if r["id"] != row["id"]]
        if not rows:
            return fail("invalid_arguments", "Keep at least one scene.")
        core.data.put(compose.DOC, rows)
        return dict(ok=True, scenes=rows)

    def imk_scene_switch(name: str = "", transition: str = "cut", seconds: float = 0.5) -> dict:
        """Show another scene to viewers: transition cut or fade, over seconds (up to 5). The old scene
        stays on until the new one has a picture. The privacy scene hides everything at once and mutes
        every sound; picking any other scene ends that. Needs a stream or a preview (imk_stream_preview)."""
        show = program.current()
        if show is None:
            return fail("not_running", "Start the preview or the stream first.")
        if transition not in ("cut", "fade"):
            return fail("invalid_arguments", "transition is cut or fade.")
        try:
            row = compose.find(core, name)
            if row["kind"] == "privacy":
                show.hide("Privacy scene.")
            else:
                show.switch(inputs.scene(core, dict(kind="scene", id=row["id"]), show.w, show.h, show.fps),
                            transition, float(seconds))
        except (TypeError, ValueError) as exc:
            return fail("invalid_arguments", exc)
        except RuntimeError as exc:
            return fail("scene_failed", exc)
        return dict(ok=True, scene=row["name"], program=show.info(), message="Viewers see %s." % row["name"])

    def imk_scene_devices() -> dict:
        """What a scene can use on this PC: cameras, open windows (use a window's id as the source's window)
        and the sound this PC offers."""
        return dict(ok=True, cameras=cameras(), **inputs.sources.choices())

    def imk_scene_obs(action: str = "status", scene: str = "", port: int = 4455) -> dict:
        """Use the OBS that runs on this PC (its WebSocket server must be on). action: status | switch (to
        scene) | preview (a picture of scene, or of the current one) | record_start | record_stop
        (answers with the file). It never starts an OBS stream or changes OBS's scenes."""
        if action not in ("status", "switch", "preview", "record_start", "record_stop"):
            return fail("invalid_arguments", "action is status, switch, preview, record_start or record_stop.")
        if action == "switch" and not scene:
            return fail("invalid_arguments", "Name the OBS scene.")
        try:
            from backend.agent.secrets import get_key_fresh
            password = (get_key_fresh(obs.SECRET_ID) or "").strip()
        except Exception:
            password = ""
        try:
            return dict(ok=True, **obs.run(action, str(scene), int(port), password))
        except (TypeError, ValueError) as exc:
            return fail("obs", exc)

    return dict(getattr(core, "stream_extras", None) or {},
                imk_scene_list=imk_scene_list, imk_scene_save=imk_scene_save, imk_scene_delete=imk_scene_delete,
                imk_scene_switch=imk_scene_switch, imk_scene_devices=imk_scene_devices, imk_scene_obs=imk_scene_obs)
