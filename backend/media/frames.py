"""Pictures for an AI agent: frames it looks at, and pictures it made itself.

An agent learns what is in a recording by looking at it: imk_media_frames saves frames at chosen
source times (or spread over the video, or one per analysed scene) as JPEG files; the agent's tool
returns the frames themselves, so it sees them and can use them as references for an image model.
imk_media_add_picture puts a picture the agent made (Codex image generation, Ducky's image tools)
into the project's media, so it can be the end card.
"""
from __future__ import annotations
import hashlib
import os
import subprocess
import time
import uuid
from pathlib import Path

MAX_FRAMES = 24
PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg")
MAX_PICTURE_BYTES = 25 * 1024 * 1024


def made_pictures(since):
    """Pictures made since `since` (epoch seconds), newest first. Codex saves the pictures it
    generates under CODEX_HOME/generated_images/<thread>/; Ducky's image tools keep theirs in
    Ducky's generated_images folder."""
    roots = [Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "generated_images"]
    try:
        from frontend.ui_web.generated_images import generated_images_dir
        roots.append(generated_images_dir())
    except Exception:
        pass
    found = []
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            try:
                if path.suffix.lower() in PICTURE_SUFFIXES and path.is_file() and path.stat().st_mtime >= since:
                    found.append((path.stat().st_mtime, path))
            except OSError:
                continue
    return [path for _, path in sorted(found, key=lambda row: row[0], reverse=True)]


def build(api, core, actions):
    data = api.data

    def asset_of(row):
        item = data.get("asset." + str(row.get("asset_ref") or ""))
        if not isinstance(item, dict):
            raise ValueError("The video's file is not in this project's store.")
        return item

    def source_path(row, asset, folder):
        if asset.get("storage") == "linked":
            from .linked import resolve_linked_source
            return resolve_linked_source(data, asset)
        from . import read_chunk_bytes
        target = folder / ("source-" + asset["id"] + ".bin")
        if target.exists() and target.stat().st_size == int(asset.get("size") or -1):
            return target
        whole = hashlib.sha256()
        with target.open("wb") as out:
            for chunk in asset.get("chunks") or []:
                raw = read_chunk_bytes(data, chunk)
                if not isinstance(raw, bytes) or hashlib.sha256(raw).hexdigest() != chunk["sha256"]:
                    raise ValueError("The stored video failed its integrity check.")
                out.write(raw)
                whole.update(raw)
        if whole.hexdigest() != asset.get("sha256"):
            target.unlink(missing_ok=True)
            raise ValueError("The stored video changed.")
        return target

    def pick_times(row, times, count):
        duration = float(row.get("duration") or 0)
        if isinstance(times, str) and times.strip():
            import json
            try:
                times = json.loads(times)
            except ValueError:
                times = [t for t in times.replace(",", " ").split()]
            times = [float(t) for t in (times if isinstance(times, list) else [times]) if str(t).replace(".", "", 1).isdigit()]
        if isinstance(times, list) and times:
            picked = [float(t) for t in times if isinstance(t, (int, float)) and t >= 0]
        else:
            scenes = [s for s in (row.get("scenes") or []) if isinstance(s, dict) and not s.get("flag")]
            n = max(1, min(MAX_FRAMES, int(count or 6)))
            if scenes and len(scenes) <= n:
                picked = [(float(s["start"]) + float(s["end"])) / 2 for s in scenes]
            elif duration > 0:
                picked = [duration * (i + .5) / n for i in range(n)]
            else:
                picked = [0.]
        if duration > 0:
            picked = [min(max(0., t), max(0., duration - .05)) for t in picked]
        return [round(t, 2) for t in picked[:MAX_FRAMES]]

    def imk_media_frames(project_id="", media_id="", times=None, count=6, width=640):
        """Frames of a video as JPEG files: at the given source times in seconds, else `count` frames
        spread over the video (one per analysed scene when it has few). Returns [{time, path}]; an
        agent's tool shows the frames themselves."""
        try:
            pid, mid = core.safe_id(project_id), core.safe_id(media_id)
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            row = next((m for m in project.get("video", {}).get("media", []) if m.get("id") == mid), None)
            if row is None:
                raise ValueError("That media is not in this project.")
            if row.get("kind") not in ("video", "image"):
                raise ValueError("Frames come from videos and pictures.")
            width = max(160, min(1920, int(width or 640)))
            folder = Path(api.local_dir("render-cache")) / "frames" / pid / mid
            folder.mkdir(parents=True, exist_ok=True)
            source = source_path(row, asset_of(row), folder)
            from ..render.runtime import _helper, _NO_WINDOW
            binaries, _ = _helper()
            ffmpeg = str(binaries()[0])
            frames = []
            for t in (pick_times(row, times, count) if row.get("kind") == "video" else [0.]):
                out = folder / ("frame-%08.2f-w%d.jpg" % (t, width))
                if not out.exists():
                    cmd = [ffmpeg, "-v", "error", "-y"] + (["-ss", "%.3f" % t] if row.get("kind") == "video" else []) + [
                        "-i", str(source), "-frames:v", "1", "-vf", "scale=%d:-2" % width, "-q:v", "3", str(out)]
                    done = subprocess.run(cmd, capture_output=True, timeout=60, creationflags=_NO_WINDOW)
                    if done.returncode != 0 or not out.exists():
                        continue
                frames.append(dict(time=t, path=str(out)))
            if not frames:
                raise ValueError("No frame could be read from this video.")
            return dict(ok=True, media_id=mid, name=row.get("name"), duration=row.get("duration"), frames=frames)
        except ValueError as exc:
            return dict(ok=False, code="frames_failed", error=str(exc))
        except Exception as exc:
            return dict(ok=False, code="frames_failed", error="Frames could not be saved: " + type(exc).__name__)

    def stored_picture(pid, asset_ref):
        """A picture already in the store (imk_gateway_generate's asset): its ref and size."""
        from . import read_chunk_bytes
        from ..artwork.assets import image_info
        item = data.get("asset." + core.safe_id(asset_ref))
        if not isinstance(item, dict) or item.get("status") != "ready" or not str(item.get("mime") or "").startswith("image/"):
            raise ValueError("That asset is not a finished picture.")
        if item.get("project_id") not in (None, pid):
            raise ValueError("That picture belongs to another project.")
        info = image_info(b"".join(read_chunk_bytes(data, chunk) for chunk in item.get("chunks") or []))
        return dict(asset_ref=item["id"], width=info["width"], height=info["height"]), item.get("name") or "Picture"

    def imk_media_add_picture(project_id="", path="", name="", minutes=60, asset_ref=""):
        """Add a picture to the project's media: the PNG/JPEG file at `path`, a stored picture
        (`asset_ref`, e.g. from imk_gateway_generate), or else the newest picture you made yourself
        in the last `minutes` (your own image generation, or Ducky's image tools). Returns the new
        media item: put its id in brief.logo_media_id for the end card."""
        try:
            pid = core.safe_id(project_id)
            if not core.get_project(pid):
                raise ValueError("Open a project first.")
            picture = None
            if asset_ref:
                ref, stem = stored_picture(pid, asset_ref)
            elif path:
                picture = Path(str(path))
                if not picture.is_absolute() or not picture.is_file():
                    raise ValueError("No picture at that path; pass an absolute path.")
                if picture.suffix.lower() not in PICTURE_SUFFIXES:
                    raise ValueError("Pictures are PNG or JPEG files.")
            else:
                window = max(1, min(24 * 60, int(minutes or 60)))
                newest = made_pictures(time.time() - window * 60)
                if not newest:
                    raise ValueError("No picture made in the last %d minutes was found. Make one first, or pass its path." % window)
                picture = newest[0]
            if picture is not None:
                if picture.stat().st_size > MAX_PICTURE_BYTES:
                    raise ValueError("The picture is over 25 MB.")
                from ..artwork.assets import persist_image
                ref, stem = persist_image(api, core, pid, picture.name, picture.read_bytes()), picture.stem
            mid = uuid.uuid4().hex
            label = str(name or "").strip()[:120] or Path(stem).stem
            fields = dict(asset_ref=ref["asset_ref"], name=label, kind="image", w=ref["width"], h=ref["height"])
            for _ in range(3):
                out = actions["imk_media_put"](project_id=pid, media_id=mid, fields=fields,
                    expected_revision=core.get_project(pid)["revision"])
                if out.get("code") != "revision_conflict":
                    break
            if not out.get("ok"):
                return out
            return dict(ok=True, item=dict(id=mid, name=label, kind="image", w=ref["width"], h=ref["height"]),
                path=str(picture) if picture is not None else "", revision=(out.get("item") or {}).get("revision"))
        except ValueError as exc:
            return dict(ok=False, code="picture_failed", error=str(exc))
        except Exception as exc:
            return dict(ok=False, code="picture_failed", error="The picture could not be added: " + type(exc).__name__)

    return {"imk_media_frames": imk_media_frames, "imk_media_add_picture": imk_media_add_picture}
