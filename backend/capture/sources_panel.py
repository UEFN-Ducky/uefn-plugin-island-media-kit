"""For the Record and Live screens: the open windows with a small picture, and how loud each sound is now.

Panel calls only. Pictures are made when the picker asks and go to the panel alone; sound is measured and
thrown away. The meter ends by itself a few seconds after the last question.
"""
from __future__ import annotations

import base64
import ctypes
import io
import math
import threading
import time
from array import array

from . import audio, windows

THUMB = 320  # widest and tallest side in pixels
PICTURES_S = 4.0  # all pictures together; the rest of the list comes without
IDLE_S = 3.0
LOOK_S = 0.3  # the levels cover this much of the past
FLOOR = -90.0


def _picture(hwnd) -> str:
    """This one window as a small JPEG data link, whatever lies over it; "" when it gives no picture."""
    from ctypes import wintypes as w
    from PIL import Image
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for call, args, result in ((user.GetDC, [w.HWND], w.HDC), (user.ReleaseDC, [w.HWND, w.HDC], ctypes.c_int),
                               (user.PrintWindow, [w.HWND, w.HDC, w.UINT], w.BOOL), (user.IsHungAppWindow, [w.HWND], w.BOOL),
                               (gdi.CreateCompatibleDC, [w.HDC], w.HDC), (gdi.DeleteDC, [w.HDC], w.BOOL),
                               (gdi.CreateCompatibleBitmap, [w.HDC, ctypes.c_int, ctypes.c_int], w.HBITMAP),
                               (gdi.SelectObject, [w.HDC, w.HGDIOBJ], w.HGDIOBJ), (gdi.DeleteObject, [w.HGDIOBJ], w.BOOL),
                               (gdi.GetDIBits, [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT],
                                ctypes.c_int)):
        call.argtypes, call.restype = args, result
    width, height = windows.size(hwnd)
    if width < 16 or height < 16 or width * height > 64_000_000 or user.IsHungAppWindow(hwnd):
        return ""  # a program that hangs would hold the whole list up
    screen = user.GetDC(None)
    memory, bitmap = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, width, height)
    try:
        before = gdi.SelectObject(memory, bitmap)
        drawn = user.PrintWindow(hwnd, memory, 1 | 2)  # the inside only, with what the graphics card drew
        gdi.SelectObject(memory, before)
        if not drawn:
            return ""
        header = ctypes.create_string_buffer(b"".join((  # BITMAPINFOHEADER: 32 bit, top row first
            (40).to_bytes(4, "little"), width.to_bytes(4, "little"), (-height).to_bytes(4, "little", signed=True),
            (1).to_bytes(2, "little"), (32).to_bytes(2, "little"), bytes(24))), 64)
        pixels = ctypes.create_string_buffer(width * height * 4)
        if gdi.GetDIBits(memory, bitmap, 0, height, pixels, header, 0) != height:
            return ""
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)
    image = Image.frombuffer("RGB", (width, height), pixels, "raw", "BGRX", 0, 1)
    image.thumbnail((THUMB, THUMB))
    if not any(high for _low, high in image.getextrema()):
        return ""  # protected or not drawn: a black tile would look like a fault
    out = io.BytesIO()
    image.save(out, "JPEG", quality=70)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def _rows(pictures=True) -> list:
    rows, until = [], time.monotonic() + PICTURES_S
    for b in windows.bindings():
        width, height = windows.size(b.hwnd)
        small = windows.minimized(b.hwnd)
        row = dict(id=b.id, title=b.label, app=b.exe, w=0 if small else width, h=0 if small else height,
                   minimized=small, thumb="", note="")
        if small:
            row["note"] = "Minimized. Open it to capture it."
        elif pictures and time.monotonic() < until:
            try:
                row["thumb"] = _picture(b.hwnd)
            except (OSError, ValueError, ImportError):
                pass
            row["note"] = "" if row["thumb"] else "No picture of this window."
        rows.append(row)
    return rows


def _db(value) -> float:
    return round(max(FLOOR, 20 * math.log10(value / 32768)), 1) if value > 0 else FLOOR


class _Ear:
    """Listens to one source and keeps only loudness numbers."""

    def __init__(self, src, device, pid, listen):
        self._looks, self._lock = [], threading.Lock()
        self.listener = listen(src, device, pid, self.push)

    def push(self, data):
        samples = array("h", data)
        if samples:
            look = (time.monotonic(), max(max(samples), -min(samples)), sum(v * v for v in samples), len(samples))
            with self._lock:
                self._looks = [x for x in self._looks if x[0] > look[0] - LOOK_S] + [look]

    def levels(self) -> tuple:
        since = time.monotonic() - LOOK_S
        with self._lock:
            looks = [x for x in self._looks if x[0] > since]
        if not looks:  # Windows sends nothing while nothing plays
            return FLOOR, FLOOR
        return _db(max(x[1] for x in looks)), _db(math.sqrt(sum(x[2] for x in looks) / sum(x[3] for x in looks)))


class Meter:
    """Ears for the sources that were asked for; all closed IDLE_S after the last question."""

    def __init__(self, listen=audio.Listener, has=audio.available):
        self.listen, self.has = listen, has
        self._ears, self._lock = {}, threading.Lock()
        self._asked = self._looked = 0.0
        self._have, self._thread = None, None

    @property
    def running(self) -> bool:
        return bool(self._ears)

    def ask(self, window="", sound="") -> list:
        with self._lock:
            now = time.monotonic()
            self._asked = now
            if self._have is None or now - self._looked > 2:
                self._have, self._looked = self.has(), now
            have, wanted = self._have, {p.strip() for p in str(sound or "").split("+") if p.strip()}
            bound = windows.parse(window) if window and windows.still_there(window) else None
            rows, keys = [], {}
            reason = ("" if have["app"] and bound else audio.NO_APP if not have["app"] else
                      "The chosen window was closed." if window else "Choose a window to hear its app.")
            rows.append(dict(id="app", kind="app", label="App", available=not reason, reason=reason))
            if not reason:
                keys["app"] = ("app", "", bound[1])
            rows.append(dict(id="desktop", kind="desktop", label="Desktop", available=have["desktop"],
                             reason="" if have["desktop"] else "No speaker or headset is connected."))
            if have["desktop"]:
                keys["desktop"] = ("desktop", "", 0)
            mics = [dict(id="mic", name="Default microphone")] if have["mics"] else []
            for mic in mics + [dict(id="mic:" + m["id"], name=m["name"]) for m in have["mics"]]:
                rows.append(dict(id=mic["id"], kind="mic", label=mic["name"], available=True, reason=""))
                # Opening a microphone shows on the PC and can change a headset's sound: only a chosen one
                if mic["id"] in wanted:
                    keys[mic["id"]] = ("mic", mic["id"][4:], 0)
            if not have["mics"]:
                rows.append(dict(id="mic", kind="mic", label="Microphone", available=False,
                                 reason="No microphone is connected."))
            gone = [self._ears.pop(k) for k in list(self._ears) if k[0] not in keys or k[1] != keys[k[0]]]
            for name, key in keys.items():
                if (name, key) not in self._ears:
                    self._ears[(name, key)] = _Ear(*key, self.listen)
            for row in rows:
                ear = self._ears.get((row["id"], keys.get(row["id"])))
                row["peak_db"], row["rms_db"] = ear.levels() if ear else (None, None)
                if ear and ear.listener.error:
                    row.update(available=False, reason="Not available: %s." % ear.listener.error, peak_db=None, rms_db=None)
            if self._ears and not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._idle, name="imk-meter", daemon=True)
                self._thread.start()
        for ear in gone:
            ear.listener.close()
        return rows

    def _idle(self):
        while True:
            time.sleep(0.2)
            with self._lock:
                if time.monotonic() - self._asked < IDLE_S:
                    continue
                ears, self._ears, self._thread = list(self._ears.values()), {}, None
            for ear in ears:
                ear.listener.close()
            return


def build(meter=None) -> dict:
    meter = meter or Meter()

    def imk_capture_windows() -> dict:
        """The open windows that can be captured: {id, title, app, w, h, minimized, thumb, note}. id is what
        imk_record_start (title) and a window source take; thumb is a small JPEG data link."""
        if not windows.WINDOWS:
            return dict(ok=True, windows=[], note=windows.UNSUPPORTED)
        return dict(ok=True, windows=_rows(), note="")

    def imk_capture_levels(window: str = "", sound: str = "") -> dict:
        """How loud each sound source is now, in dB below full scale. window: the chosen window's id, for its app
        sound. sound: the chosen sources joined by + (their ids); a microphone is only opened when it is named."""
        return dict(ok=True, sources=meter.ask(str(window or ""), str(sound or "")))

    imk_capture_windows.panel_only = imk_capture_levels.panel_only = True
    return dict(imk_capture_windows=imk_capture_windows, imk_capture_levels=imk_capture_levels)
