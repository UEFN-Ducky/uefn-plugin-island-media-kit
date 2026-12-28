"""Sound for captures: one app, the desktop and microphones, each kept as its own track.

Ducky's ffmpeg has no WASAPI input, so on Windows the sound is read here (WASAPI loopback, process
loopback, microphones) and handed to ffmpeg as one PCM input with two channels per source, all on one
clock (see feed.py). Only the standard library.

A choice is ``auto``, ``none``, or sources joined by ``+``: ``app``, ``desktop``, ``mic`` or
``mic:<device id or name>``. ``auto`` is the app's own sound for a window and the desktop for a screen.
It never adds a microphone, and never takes the desktop because an app's sound is missing.
"""
from __future__ import annotations

import ctypes
import json
import sys
import threading
from ctypes import byref, c_int, c_uint32, c_uint64, c_void_p, c_wchar_p

WINDOWS = sys.platform == "win32"
RATE = 48000
WANTED = "imk-sound"  # audio_input's answer until candidates() knows the window
PREFIX = "imk-sound:"  # the finished input, opened by feed.popen
APP_BUILD = 19041  # first Windows build whose process loopback works
NO_APP = ("App sound isn't available on this computer. Choose desktop sound, a microphone or no sound.")
TWICE = "Desktop sound already holds the app's sound, so it would be heard twice. Choose one of them."


class SoundUnavailable(ValueError):
    """The chosen sound can't be captured; the message says which and what to choose instead."""


def app_sound_available() -> bool:
    return WINDOWS and sys.getwindowsversion().build >= APP_BUILD


def tracks(choice, target, game=False) -> list:
    """[{src, id, label, optional}] for a sound choice, in track order."""
    choice = str(choice or "auto").strip()
    if choice in ("none", "off"):
        return []
    windowed = target != "screen"
    if choice == "auto":
        if windowed and not app_sound_available():
            return []  # silent and said so by available(); never the whole desktop instead
        choice = "app" if windowed else "desktop"
        optional = True
    else:
        optional = False
    out = []
    for part in choice.split("+"):
        src, _, device = part.strip().partition(":")
        if src == "dshow":  # the older way to name a microphone
            src = "mic"
        if src == "app" and not windowed:
            raise SoundUnavailable("App sound needs a window. Choose desktop sound for a screen.")
        if src == "app" and not app_sound_available():
            raise SoundUnavailable(NO_APP)
        if src not in ("app", "desktop", "mic"):
            raise SoundUnavailable("Sound is auto, none, or app, desktop and mic joined by +.")
        label = {"app": "Game" if game else "App", "desktop": "Desktop", "mic": "Mic"}[src]
        same = sum(1 for t in out if t["src"] == src)
        if same and (src != "mic" or any(t["src"] == "mic" and t["id"] == device for t in out)):
            continue
        out.append(dict(src=src, id=device, label=label + (" %d" % (same + 1) if same else ""), optional=optional))
    if {"app", "desktop"} <= {t["src"] for t in out}:
        raise SoundUnavailable(TWICE)
    return out


def input_args(chosen: list, bind: str = "", sync: int | None = None) -> list:
    """ffmpeg input args for these tracks. sync: the picture's input index when its times are wall clock."""
    if not chosen:
        return []
    spec = PREFIX + json.dumps(dict(tracks=chosen, bind=bind), separators=(",", ":"))
    count = 2 * len(chosen)
    timing = ["-use_wallclock_as_timestamps", "1", "-isync", str(sync)] if sync is not None else []
    return ["-thread_queue_size", "1024", "-probesize", "32", "-analyzeduration", "0", *timing, "-f", "s16le",
            "-ar", str(RATE), "-ch_layout", "stereo" if count == 2 else "%dC" % count, "-i", spec]


def spec_of(inputs) -> tuple:
    """(ffmpeg input index, spec) of the sound input inside ffmpeg args, or (None, None)."""
    index = -1
    for at, arg in enumerate(inputs):
        if arg != "-i" or at + 1 >= len(inputs):
            continue
        index += 1
        if str(inputs[at + 1]).startswith(PREFIX):
            return index, json.loads(inputs[at + 1][len(PREFIX):])
    return None, None


def mix_graph(inputs, out="mix") -> str:
    """Filter that turns the sound input into one stereo mix ``[out]``; "" when there is no such input."""
    index, spec = spec_of(inputs)
    if spec is None:
        return ""
    count = len(spec["tracks"])
    steady = "aresample=async=1000"
    if count == 1:
        return "[%d:a]%s[%s]" % (index, steady, out)
    left, right = ("+".join("c%d" % (2 * i + side) for i in range(count)) for side in (0, 1))
    return "[%d:a]%s,pan=stereo|c0=%s|c1=%s,alimiter=limit=0.95:level=0[%s]" % (index, steady, left, right, out)


def track_args(inputs) -> list:
    """Output args for a recording: the mix first (what every player plays), then each source on its own."""
    index, spec = spec_of(inputs)
    if spec is None:
        return []
    labels = [t["label"] for t in spec["tracks"]]
    if len(labels) == 1:
        return ["-filter_complex", mix_graph(inputs), "-map", "0:v:0", "-map", "[mix]",
                "-metadata:s:a:0", "title=" + labels[0], "-metadata:s:a:0", "handler_name=" + labels[0]]
    graph, maps = [], ["-map", "0:v:0", "-map", "[mix]"]
    names = "".join("[s%d]" % i for i in range(len(labels) + 1))
    graph.append("[%d:a]aresample=async=1000,asplit=%d%s" % (index, len(labels) + 1, names))
    mixed = mix_graph(inputs).split(",", 1)[1]
    graph.append("[s0]" + mixed)
    for i in range(len(labels)):
        graph.append("[s%d]pan=stereo|c0=c%d|c1=c%d[t%d]" % (i + 1, 2 * i, 2 * i + 1, i))
        maps += ["-map", "[t%d]" % i]
    named = []
    for i, label in enumerate(["Mix"] + labels):
        named += ["-metadata:s:a:%d" % i, "title=" + label, "-metadata:s:a:%d" % i, "handler_name=" + label,
                  "-disposition:a:%d" % i, "default" if i == 0 else "0"]
    return ["-filter_complex", ";".join(graph), *maps, *named]


# ── WASAPI through ctypes ─────────────────────────────────

class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]


def _guid(text):
    import uuid
    return GUID((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


class _Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", c_uint32), ("bytes_s", c_uint32),
                ("align", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("extra", ctypes.c_uint16)]


class _PropKey(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", c_uint32)]


class _Variant(ctypes.Structure):  # PROPVARIANT, as a string or a blob
    _fields_ = [("vt", ctypes.c_uint16), ("pad", ctypes.c_uint16 * 3), ("a", c_void_p), ("b", c_void_p)]


class _Activation(ctypes.Structure):  # AUDIOCLIENT_ACTIVATION_PARAMS for process loopback
    _fields_ = [("type", c_int), ("pid", c_uint32), ("mode", c_int)]


_ENUM_CLS, _ENUM = "BCDE0395-E52F-467C-8E3D-C4579291692E", "A95664D2-9614-4F35-A746-DE8DB63617E6"
_CLIENT, _CAPTURE = "1CB9AD4C-DBFA-4C32-B178-C2F568A703B2", "C8ADBD64-E71E-48A0-A4DE-185C395CD317"
_AGILE, _HANDLER, _UNKNOWN = ("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90", "41D949AB-9862-444A-80F6-C261334DA5EB",
                              "00000000-0000-0000-C000-000000000046")


class AudioError(OSError):
    pass


def _call(ptr, slot, *args):
    """Call method ``slot`` of a COM object; a failure raises AudioError."""
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(c_void_p))).contents
    kinds = [a if isinstance(a, type) else type(a) for a in args]
    kinds = [c_void_p if k.__name__ in ("CArgObject", "NoneType") else k for k in kinds]
    code = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *kinds)(table[slot])(ptr, *args)
    if code < 0:
        raise AudioError("audio device error 0x%08X" % (code & 0xFFFFFFFF))
    return code


def _release(ptr):
    if ptr:
        table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(c_void_p))).contents
        ctypes.WINFUNCTYPE(c_uint32, c_void_p)(table[2])(ptr)


def _com():
    ctypes.windll.ole32.CoInitializeEx(None, 0)  # multithreaded; already done is fine


def _enumerator():
    out = c_void_p()
    cls, iid = _guid(_ENUM_CLS), _guid(_ENUM)
    code = ctypes.windll.ole32.CoCreateInstance(byref(cls), None, 23, byref(iid), byref(out))
    if code < 0:
        raise AudioError("no audio service")
    return out


def _device_id(device) -> str:
    text = c_wchar_p()
    _call(device, 5, byref(text))
    value = text.value
    ctypes.windll.ole32.CoTaskMemFree(text)
    return value


def _device_name(device) -> str:
    store, value = c_void_p(), _Variant()
    _call(device, 4, c_uint32(0), byref(store))
    try:
        key = _PropKey(_guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)
        _call(store, 5, byref(key), byref(value))
        name = ctypes.wstring_at(value.a) if value.vt == 31 and value.a else ""
        ctypes.windll.ole32.PropVariantClear(byref(value))
        return name
    finally:
        _release(store)


def _in_thread(work):
    """Run COM work on its own thread, so the caller's COM state is never touched."""
    box = {}

    def go():
        _com()
        try:
            box["value"] = work()
        except (OSError, ValueError) as exc:
            box["error"] = exc
        finally:
            ctypes.windll.ole32.CoUninitialize()

    thread = threading.Thread(target=go, name="imk-audio-ask", daemon=True)
    thread.start()
    thread.join(5)
    if "error" in box:
        raise box["error"]
    if "value" not in box:
        raise AudioError("the audio service did not answer")
    return box["value"]


def microphones() -> list:
    """[{id, name}] of the microphones that are plugged in."""
    if not WINDOWS:
        return []

    def ask():
        enum, group, count, out = _enumerator(), c_void_p(), c_uint32(), []
        try:
            _call(enum, 3, c_int(1), c_uint32(1), byref(group))
            _call(group, 3, byref(count))
            for i in range(count.value):
                device = c_void_p()
                _call(group, 4, c_uint32(i), byref(device))
                try:
                    out.append(dict(id=_device_id(device), name=_device_name(device)))
                finally:
                    _release(device)
        finally:
            _release(group)
            _release(enum)
        return out

    try:
        return _in_thread(ask)
    except OSError:
        return []


def _has_output() -> bool:
    def ask():
        enum, device = _enumerator(), c_void_p()
        try:
            _call(enum, 4, c_int(0), c_int(0), byref(device))
            return True
        finally:
            _release(device)
            _release(enum)

    try:
        return _in_thread(ask)
    except OSError:
        return False


def available() -> dict:
    """What this computer can really record, with a plain reason for what it can't."""
    if not WINDOWS:
        return dict(app=False, desktop=False, mics=[], note=NO_APP)
    app, desktop = app_sound_available(), _has_output()
    note = "" if app else NO_APP
    if not desktop:
        note = (note + " No speaker or headset is connected, so there is no desktop sound.").strip()
    return dict(app=app, desktop=desktop, mics=microphones(), note=note)


def _process_client(pid):
    """An IAudioClient that hears one process and its children (ActivateAudioInterfaceAsync)."""
    done = threading.Event()
    known = {bytes(_guid(g).data) for g in (_AGILE, _HANDLER, _UNKNOWN)}
    query_t = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, c_void_p, ctypes.POINTER(c_void_p))
    count_t = ctypes.WINFUNCTYPE(c_uint32, c_void_p)
    done_t = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, c_void_p)

    def query(this, iid, out):
        if ctypes.string_at(iid, 16) in known:
            out[0] = this
            return 0
        out[0] = None
        return ctypes.c_long(0x80004002).value

    def completed(_this, _operation):
        done.set()
        return 0

    methods = [query_t(query), count_t(lambda _t: 1), count_t(lambda _t: 1), done_t(completed)]
    table = (c_void_p * 4)(*[ctypes.cast(m, c_void_p) for m in methods])
    handler = (c_void_p * 1)(ctypes.addressof(table))
    params = _Activation(1, pid, 0)  # process loopback, the process and its children
    blob = _Variant(65, (0, 0, 0), ctypes.sizeof(params), ctypes.addressof(params))
    operation, iid = c_void_p(), _guid(_CLIENT)
    activate = ctypes.WinDLL("mmdevapi").ActivateAudioInterfaceAsync
    activate.argtypes = [c_wchar_p, c_void_p, c_void_p, c_void_p, c_void_p]
    activate.restype = ctypes.c_long
    code = activate("VAD\\Process_Loopback", byref(iid), byref(blob), handler, byref(operation))
    if code < 0:
        raise AudioError("app sound refused 0x%08X" % (code & 0xFFFFFFFF))
    # Kept on the function: Windows may still call back after a timeout.
    _process_client.alive = getattr(_process_client, "alive", [])[-8:] + [(methods, table, handler, params, blob)]
    try:
        if not done.wait(5):
            raise AudioError("app sound did not start")
        result, client = ctypes.c_long(), c_void_p()
        _call(operation, 3, byref(result), byref(client))
        if result.value < 0 or not client.value:
            raise AudioError("app sound refused 0x%08X" % (result.value & 0xFFFFFFFF))
        return client
    finally:
        _release(operation)


def _device_client(src, wanted):
    enum, device, client, iid = _enumerator(), c_void_p(), c_void_p(), _guid(_CLIENT)
    try:
        if src == "mic" and wanted:
            found = next((m["id"] for m in microphones() if wanted in (m["id"], m["name"])), None)
            if not found:
                raise AudioError("the microphone is not connected")
            _call(enum, 5, c_wchar_p(found), byref(device))
        else:
            _call(enum, 4, c_int(1 if src == "mic" else 0), c_int(0), byref(device))
        _call(device, 3, byref(iid), c_uint32(23), None, byref(client))
        return client
    finally:
        _release(device)
        _release(enum)


class Listener:
    """Reads one source on its own thread and hands 48 kHz stereo 16-bit PCM to ``push``.

    A device that goes away is opened again when it is back; another one is never taken for a chosen one.
    """

    def __init__(self, src, device, pid, push):
        self.src, self.device, self.pid, self.push = src, device, pid, push
        self.error = ""
        self._stop, self._ready = threading.Event(), threading.Event()
        self._thread = threading.Thread(target=self._run, name="imk-sound-" + src, daemon=True)
        self._thread.start()

    def wait_ready(self, timeout=6) -> bool:
        """True once sound can arrive; False (see error) when the source can't be opened."""
        self._ready.wait(timeout)
        return self._ready.is_set() and not self.error

    def close(self):
        self._stop.set()
        if self._thread is not threading.current_thread():
            self._thread.join(3)

    def _run(self):
        _com()
        try:
            while not self._stop.is_set():
                try:
                    self._listen()
                except OSError as exc:
                    self.error = str(exc) or type(exc).__name__
                    self._ready.set()
                    self._stop.wait(0.5)
        finally:
            ctypes.windll.ole32.CoUninitialize()

    def _listen(self):
        client = _process_client(self.pid) if self.src == "app" else _device_client(self.src, self.device)
        capture, iid = c_void_p(), _guid(_CAPTURE)
        try:
            fmt = _Format(1, 2, RATE, RATE * 4, 4, 16, 0)
            # AUTOCONVERTPCM + SRC_DEFAULT_QUALITY: Windows converts any device format to ours
            flags = 0x88000000 | (0 if self.src == "mic" else 0x20000)  # LOOPBACK
            _call(client, 3, c_int(0), c_uint32(flags), ctypes.c_int64(2_000_000), ctypes.c_int64(0), byref(fmt), None)
            _call(client, 14, byref(iid), byref(capture))
            _call(client, 10)
            self.error = ""
            self._ready.set()
            size, data, frames, flag = c_uint32(), c_void_p(), c_uint32(), c_uint32()
            while not self._stop.wait(0.005):
                while True:
                    _call(capture, 5, byref(size))
                    if not size.value:
                        break
                    _call(capture, 3, byref(data), byref(frames), byref(flag), byref(c_uint64()), byref(c_uint64()))
                    count = frames.value * 4
                    self.push(bytes(count) if flag.value & 2 else ctypes.string_at(data, count))  # 2 = silent
                    _call(capture, 4, c_uint32(frames.value))
            _call(client, 11)
        finally:
            _release(capture)
            _release(client)
