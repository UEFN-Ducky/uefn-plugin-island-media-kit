"""The ``.motion.html`` scene format and its validator.

A motion scene is one self-contained HTML file driven only by time. It declares its clock in
``<meta name="motion:...">`` tags and draws a frame from ``render(t)``:

    <meta name="motion:duration" content="5">      seconds, 0 < d <= MAX_DURATION
    <meta name="motion:bpm" content="120">         30..300, optional (default 120)
    <meta name="motion:size" content="1280x720">   even width x height, optional (default 1280x720)
    <script> function render(t, ctx, w, h) { ... } </script>

``render`` is called with the scene time in seconds, the 2D context of ``<canvas id="stage">``
and the canvas size. It must be a pure function of ``t`` so the chat preview and the export draw
the same picture. A scene may not reach outside itself: remote URLs, imports, network calls and
code built at runtime are refused (``data:`` pictures are the only external-looking source).
"""
from __future__ import annotations
import re

MAX_DURATION = 300.0
MIN_BPM, MAX_BPM = 30.0, 300.0
MAX_SIDE = 3840
MIN_SIDE = 16
MAX_BYTES = 512 * 1024
DEFAULT_BPM = 120.0
DEFAULT_SIZE = (1280, 720)

META = re.compile(r"""<meta\s+name\s*=\s*["']motion:(\w+)["']\s+content\s*=\s*["']([^"']*)["']\s*/?>""", re.I)
RENDER_DEF = re.compile(r"(?:\bfunction\s+render\s*\(|\b(?:const|let|var)\s+render\s*=|\bwindow\.render\s*=|\brender\s*=\s*(?:async\s*)?(?:function|\())")
SIZE = re.compile(r"^(\d{2,5})\s*[xX]\s*(\d{2,5})$")

# Each rule is (pattern, message). Any hit refuses the scene.
FORBIDDEN = (
    (re.compile(r"\b(?:https?|wss?|ftp|file|blob|javascript)\s*:", re.I), "remote or non-local URL"),
    (re.compile(r"""(?:\b(?:src|href|action|poster|srcset|data|formaction)\s*=|url\s*\(|@import)\s*["']?\s*//""", re.I), "protocol-relative URL"),
    (re.compile(r"""\b(?:src|href|action|poster|formaction)\s*=\s*["']?\s*(?!data:|#)[^\s"'>]""", re.I), "src/href that is not an inline data: URI"),
    (re.compile(r"""url\s*\(\s*["']?\s*(?!data:|#)[^\s"')]""", re.I), "CSS url() that is not an inline data: URI"),
    (re.compile(r"@import", re.I), "CSS @import"),
    (re.compile(r"<\s*(?:link|iframe|frame|embed|object|base|form)\b", re.I), "external-content element"),
    (re.compile(r"""<\s*script\b[^>]*\b(?:src|type\s*=\s*["']?module)""", re.I), "script src or module script"),
    (re.compile(r"\bimport\s*\(|^\s*import\s+.+\s+from\s", re.M), "dynamic or static import"),
    (re.compile(r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|Worker|SharedWorker|RTCPeerConnection)\b"), "network or worker API"),
    (re.compile(r"\beval\s*\(|\bnew\s+Function\b|\bFunction\s*\(|\bdocument\s*\.\s*write"), "code built at runtime"),
    (re.compile(r"""\.\s*(?:src|href|srcset)\s*=|setAttribute\s*\(\s*["'](?:src|href|srcset|data)["']""", re.I), "script assigning a source or link"),
    (re.compile(r"\bnew\s+Image\b|\bnew\s+Audio\b|\bnavigator\s*\.|\blocation\s*[.=]|\bwindow\s*\.\s*open\b"), "browser API that can leave the scene"),
)


class SceneError(ValueError):
    pass


def parse_size(value):
    m = SIZE.match(str(value or "").strip())
    if not m:
        raise SceneError("size must look like 1280x720")
    w, h = int(m.group(1)), int(m.group(2))
    if not (MIN_SIDE <= w <= MAX_SIDE and MIN_SIDE <= h <= MAX_SIDE):
        raise SceneError("size sides must be between %d and %d" % (MIN_SIDE, MAX_SIDE))
    if w % 2 or h % 2:
        raise SceneError("size sides must be even (video encoders need it)")
    return w, h


def _number(raw, name):
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError):
        raise SceneError("%s must be a number" % name)
    if value != value or value in (float("inf"), float("-inf")):
        raise SceneError("%s must be finite" % name)
    return value


def parse_scene(html):
    """The scene's clock: dict(duration, bpm, size=(w, h)). Raises SceneError."""
    metas = {}
    for key, value in META.findall(str(html or "")):
        metas.setdefault(key.lower(), value)
    if "duration" not in metas:
        raise SceneError('missing <meta name="motion:duration" content="seconds">')
    duration = _number(metas["duration"], "duration")
    if not 0 < duration <= MAX_DURATION:
        raise SceneError("duration must be above 0 and at most %d seconds" % MAX_DURATION)
    bpm = _number(metas["bpm"], "bpm") if "bpm" in metas else DEFAULT_BPM
    if not MIN_BPM <= bpm <= MAX_BPM:
        raise SceneError("bpm must be between %d and %d" % (MIN_BPM, MAX_BPM))
    size = parse_size(metas["size"]) if "size" in metas else DEFAULT_SIZE
    return dict(duration=duration, bpm=bpm, size=size)


def validate_scene(html):
    """Check a scene. Returns dict(ok, errors, duration, bpm, size); never raises."""
    errors = []
    text = html if isinstance(html, str) else ""
    result = dict(ok=False, errors=errors, duration=None, bpm=None, size=None)
    if not text.strip():
        errors.append("The scene is empty.")
        return result
    if len(text.encode("utf-8")) > MAX_BYTES:
        errors.append("The scene is larger than %d KB." % (MAX_BYTES // 1024))
        return result
    try:
        clock = parse_scene(text)
        result.update(duration=clock["duration"], bpm=clock["bpm"], size=clock["size"])
    except SceneError as exc:
        errors.append(str(exc))
    if not RENDER_DEF.search(text):
        errors.append("The scene must define render(t).")
    for pattern, message in FORBIDDEN:
        hit = pattern.search(text)
        if hit:
            errors.append("Not allowed: %s (%s)." % (message, hit.group(0).strip()[:40]))
    result["ok"] = not errors
    return result


def frame_count(duration, fps):
    """Frames in a render: exactly round(duration * fps), at least 1 (5 s at 30 fps -> 150)."""
    return max(1, int(round(float(duration) * float(fps))))


def frame_times(duration, fps):
    """Scene time of every frame: frame i is drawn at i / fps (never the end instant)."""
    return [i / float(fps) for i in range(frame_count(duration, fps))]
