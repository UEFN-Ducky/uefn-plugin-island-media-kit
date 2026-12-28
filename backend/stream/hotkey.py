"""One key that hides the stream from inside any program, while a stream runs and only then.

Windows tells this thread when exactly this key is pressed (``RegisterHotKey``). There is no keyboard
hook: no other key is seen. It only hides; showing the picture again is a button.
"""
from __future__ import annotations

import ctypes
import sys
import threading

WINDOWS = sys.platform == "win32"
KEY = "Ctrl+Shift+H"
MODS, VK = 0x0002 | 0x0004, 0x48  # control, shift; H
NO_REPEAT = 0x4000
ID = 0x494D  # any number of our own, below 0xC000
WM_QUIT, WM_HOTKEY = 0x0012, 0x0312
TAKEN = 1409  # ERROR_HOTKEY_ALREADY_REGISTERED
IDLE = dict(key=KEY, active=False, reason="Works while a stream runs.")


def _user32():
    from ctypes import wintypes as w
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]
    user.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
    user.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
    user.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
    user.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
    return user


class HideKey:
    """Calls ``hide()`` when the key is pressed, from start() until stop()."""

    def __init__(self, hide, note=lambda _m: None):
        self.hide, self.note = hide, note
        self.active, self.reason = False, ""
        self.thread_id = 0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="imk-stream-key", daemon=True)

    def start(self):
        if not WINDOWS:
            self.reason = "A key that works in every program is only available on Windows."
            return self
        self._thread.start()
        self._ready.wait(5)
        if not self.active:
            self.note(self.reason)
        return self

    def stop(self):
        """The key is free again on return."""
        self.active, self.reason = False, IDLE["reason"]
        if self._thread.ident:
            if self.thread_id:
                _user32().PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
            self._thread.join(5)

    def info(self) -> dict:
        return dict(key=KEY, active=self.active, reason=self.reason)

    def _run(self):
        from ctypes import wintypes as w
        try:
            user, message = _user32(), w.MSG()
            user.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # gives this thread its message queue
            if not user.RegisterHotKey(None, ID, MODS | NO_REPEAT, VK):
                self.reason = ("Another program already uses %s." % KEY if ctypes.get_last_error() == TAKEN
                               else "Windows did not allow %s." % KEY)
                return
            self.thread_id, self.active = ctypes.windll.kernel32.GetCurrentThreadId(), True
        except (AttributeError, OSError):
            self.reason = "Windows did not allow %s." % KEY
            return
        finally:
            self._ready.set()
        try:
            while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam == ID:
                    try:
                        self.hide()
                    except Exception as exc:  # the next press must still work
                        self.note("The hide key failed: " + type(exc).__name__)
        finally:
            user.UnregisterHotKey(None, ID)
            self.active = False
