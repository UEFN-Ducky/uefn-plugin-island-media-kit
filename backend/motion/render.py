"""Frame-exact render of a motion scene, piped to ffmpeg.

Frame ``i`` of a ``fps`` render is the scene drawn at ``t = i / fps``; a 5 s scene at 30 fps is
exactly 150 frames. A *rasterizer* turns ``(t, index)`` into one frame: raw RGBA (``width * height * 4``
bytes) or a PNG; the panel's canvas, or any other engine, supplies it. A rasterizer with
``prepare(times)`` is told every frame time first, so it can fetch frames in batches. Frames go to
ffmpeg's stdin (``rawvideo`` or ``image2pipe``) in order, and the render fails unless exactly the
planned number was written.
"""
from __future__ import annotations
import subprocess
from pathlib import Path

from .scene import frame_count, frame_times

MAX_FPS = 120
MAX_FRAMES = 36000
PNG = b"\x89PNG\r\n\x1a\n"


class RenderError(RuntimeError):
    pass


def h264_encoder():
    """This PC's working H.264 encoder (the app's bundled ffmpeg has no libx264)."""
    try:
        from backend.agent.video.encoder import pick_encoder
        return pick_encoder()
    except Exception:
        return "libx264"


def encoder_command(ffmpeg, out_path, size, fps, frames, encoder=None, png=False):
    """ffmpeg reads RGBA frames (or PNGs when ``png``) from stdin and stops after exactly ``frames``.
    A ``.webm`` keeps the alpha channel (VP9 yuva420p), for overlays; anything else is H.264."""
    w, h = size
    if png:
        source = ["-f", "image2pipe", "-c:v", "png", "-framerate", str(fps), "-i", "-"]
    else:
        source = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", "%dx%d" % (w, h), "-framerate", str(fps), "-i", "-"]
    if str(out_path).lower().endswith(".webm"):
        codec = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30"]
    else:
        # A rate every encoder understands: left alone, some give a full HD film 2 Mbit/s. The export encodes this again.
        rate = max(4_000_000, int(w * h * fps * .2))
        codec = ["-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", encoder or h264_encoder(), "-pix_fmt", "yuv420p",
                 "-b:v", str(rate), "-maxrate", str(rate * 2), "-bufsize", str(rate * 4),
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart"]
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", *source,
            "-frames:v", str(frames), "-an", *codec, str(out_path)]


def plan(duration, fps):
    fps = float(fps)
    if not 1 <= fps <= MAX_FPS:
        raise RenderError("fps must be between 1 and %d" % MAX_FPS)
    n = frame_count(duration, fps)
    if n > MAX_FRAMES:
        raise RenderError("A render is limited to %d frames." % MAX_FRAMES)
    return n


def png_size(frame):
    """(width, height) of PNG bytes, or None when they are not a PNG."""
    if len(frame) < 24 or bytes(frame[:8]) != PNG or bytes(frame[12:16]) != b"IHDR":
        return None
    return int.from_bytes(frame[16:20], "big"), int.from_bytes(frame[20:24], "big")


def render_scene(scene, rasterizer, out_path, **how):
    """``_render_scene``, after which a rasterizer that keeps programs open (``close``) ends them."""
    try:
        return _render_scene(scene, rasterizer, out_path, **how)
    finally:
        getattr(rasterizer, "close", lambda: None)()


def _render_scene(scene, rasterizer, out_path, fps=30, ffmpeg="ffmpeg", command=None, on_progress=None, encoder=None):
    """Render ``scene`` (dict with duration and size) to ``out_path``. Returns dict(frames, fps, path).

    Frames are raw RGBA (width*height*4 bytes) or PNG of that size; the first frame decides which,
    and every frame must match it. ``command`` replaces the ffmpeg command line (tests, custom
    encoders); ``command(png)`` may also be a callable. Raises RenderError.
    """
    w, h = scene["size"]
    n = plan(scene["duration"], fps)
    size_bytes = w * h * 4
    times = list(frame_times(scene["duration"], fps))
    prepare = getattr(rasterizer, "prepare", None)
    if prepare:
        prepare(times)
    try:
        first = rasterizer(times[0], 0) if times else b""
    except Exception as exc:
        raise RenderError("Frame 0 could not be drawn: %s" % exc)
    png = isinstance(first, (bytes, bytearray, memoryview)) and png_size(first) is not None
    if callable(command):
        cmd = list(command(png))
    else:
        cmd = list(command) if command else encoder_command(ffmpeg, out_path, (w, h), fps, n, encoder=encoder, png=png)
    Path(str(out_path)).parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window
    except OSError as exc:
        raise RenderError("ffmpeg could not start: %s" % exc)
    written = 0
    try:
        for index, t in enumerate(times):
            frame = first if index == 0 else rasterizer(t, index)
            if not isinstance(frame, (bytes, bytearray, memoryview)):
                raise RenderError("Frame %d is not image bytes." % index)
            if png and png_size(frame) != (w, h):
                raise RenderError("Frame %d must be a %dx%d PNG." % (index, w, h))
            if not png and len(frame) != size_bytes:
                raise RenderError("Frame %d must be %d bytes of RGBA (%dx%d)." % (index, size_bytes, w, h))
            try:
                proc.stdin.write(frame)
            except (BrokenPipeError, OSError):
                raise RenderError("ffmpeg stopped after %d of %d frames." % (written, n))
            written += 1
            if on_progress and (written % 15 == 0 or written == n):
                on_progress(written, n)
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace").strip()
        code = proc.wait(timeout=600)
    except RenderError:
        proc.kill()
        proc.wait()
        raise
    except Exception as exc:
        proc.kill()
        proc.wait()
        raise RenderError("The render failed: %s" % exc)
    finally:
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            try:
                pipe.close()
            except Exception:
                pass
    if code != 0:
        raise RenderError("ffmpeg failed (%s): %s" % (code, err[-300:]))
    if written != n:
        raise RenderError("Wrote %d frames, expected %d." % (written, n))
    return dict(frames=written, fps=fps, path=str(out_path))
