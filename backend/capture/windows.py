"""One window, held by handle and by the process that owns it. A title is only a label.

A :class:`Binding` names a window handle, its process and thread, and when that process started, so a
reused handle or a second window with the same name is never taken for it. Everything that captures a
window goes through :func:`resolve` (pick or refuse) and :func:`still_there` (same window as before).
Only the standard library.
"""
from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass

WINDOWS = sys.platform == "win32"
PREFIX = "win:"
# target -> (executable, how its window title ends or starts, the name people know)
GAMES = {
    "uefn": ("unrealeditorfortnite-win64-shipping.exe", "unreal editor for fortnite", "Unreal Editor for Fortnite"),
    "fortnite": ("fortniteclient-win64-shipping.exe", "fortnite", "Fortnite"),
}
# These windows are the desktop itself
SHELL_CLASSES = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd"}
EMPTY = "Pick the window to capture. Nothing was started."
UNSUPPORTED = "Capturing one window isn't available on this computer. Choose Screen to capture everything on it."


class SourceUnavailable(ValueError):
    """The chosen source can't be captured. The message says why; nothing else is captured instead."""


@dataclass(frozen=True)
class Binding:
    kind: str  # screen | window
    label: str = ""
    hwnd: int = 0
    pid: int = 0
    tid: int = 0
    started: int = 0  # process creation time (100 ns ticks); 0 when Windows does not tell
    exe: str = ""
    game: bool = False

    @property
    def id(self) -> str:
        if self.kind != "window":
            return self.kind
        return "%s%x:%d:%d:%d" % (PREFIX, self.hwnd, self.pid, self.tid, self.started)

    @property
    def key(self) -> tuple:
        return self.hwnd, self.pid, self.tid, self.started


SCREEN = Binding("screen", "Screen")


def _api():
    """user32, kernel32 and dwmapi with the argument types set (handles are 64 bit)."""
    from ctypes import wintypes as w
    user, kernel, dwm = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.dwmapi
    if not getattr(_api, "ready", False):
        user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        user.GetWindowThreadProcessId.restype = w.DWORD
        user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        for name in ("IsWindow", "IsWindowVisible", "IsIconic"):
            getattr(user, name).argtypes = [w.HWND]
        user.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        user.GetWindow.argtypes, user.GetWindow.restype = [w.HWND, w.UINT], w.HWND
        user.GetAncestor.argtypes, user.GetAncestor.restype = [w.HWND, w.UINT], w.HWND
        user.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
        kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
        kernel.CloseHandle.argtypes = [w.HANDLE]
        kernel.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
        kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
        _api.ready = True
    return user, kernel, dwm


def _process(pid: int) -> tuple:
    """(creation time, executable name) of a process, (0, "") when it can't be read."""
    from ctypes import wintypes as w
    _user, kernel, _dwm = _api()
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0, ""
    try:
        times = [w.FILETIME() for _ in range(4)]
        started = 0
        if kernel.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            started = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        size = w.DWORD(1024)
        path = ctypes.create_unicode_buffer(size.value)
        ok = kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
        return started, os.path.basename(path.value) if ok else ""
    finally:
        kernel.CloseHandle(handle)


def _text(call, hwnd) -> str:
    buf = ctypes.create_unicode_buffer(512)
    call(hwnd, buf, 512)
    return buf.value.strip()


def _bind(hwnd: int):
    """The Binding of a live top-level window, or None (gone, or a part of the desktop itself)."""
    from ctypes import wintypes as w
    user, _kernel, _dwm = _api()
    if not hwnd or not user.IsWindow(hwnd) or user.GetAncestor(hwnd, 2) != hwnd:
        return None
    if _text(user.GetClassNameW, hwnd).lower() in SHELL_CLASSES:
        return None
    pid = w.DWORD()
    tid = user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not tid or not pid.value:
        return None
    started, exe = _process(pid.value)
    return Binding("window", _text(user.GetWindowTextW, hwnd) or exe or "Window", hwnd, pid.value, tid, started, exe)


def size(hwnd: int) -> tuple:
    """The picture area in real pixels, whatever scaling this process runs under."""
    from ctypes import wintypes as w
    user, _kernel, _dwm = _api()
    rect, old = w.RECT(), None
    try:
        aware = user.SetThreadDpiAwarenessContext
        aware.argtypes, aware.restype = [ctypes.c_void_p], ctypes.c_void_p
        old = aware(ctypes.c_void_p(-4))
    except AttributeError:
        aware = None
    try:
        user.GetClientRect(hwnd, ctypes.byref(rect))
    finally:
        if aware and old:
            aware(old)
    return rect.right - rect.left, rect.bottom - rect.top


def minimized(hwnd: int) -> bool:
    return bool(_api()[0].IsIconic(hwnd))


def _listed(hwnd) -> bool:
    """Would a person see this window in the task switcher?"""
    user, _kernel, dwm = _api()
    if not user.IsWindowVisible(hwnd) or user.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
        return False
    cloaked = ctypes.c_int()
    dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
    return not cloaked.value and bool(_text(user.GetWindowTextW, hwnd))


def bindings() -> list:
    """Every window that can be chosen, front to back."""
    if not WINDOWS:
        return []
    from ctypes import wintypes as w
    found = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _arg):
        if _listed(hwnd):
            made = _bind(hwnd)
            if made:
                found.append(made)
        return True

    _api()[0].EnumWindows(each, 0)
    return found


def parse(text: str):
    """(hwnd, pid, tid, started) of a binding id, or None when the text is not one."""
    parts = str(text or "")[len(PREFIX):].split(":") if str(text or "").startswith(PREFIX) else []
    try:
        return (int(parts[0], 16), int(parts[1]), int(parts[2]), int(parts[3])) if len(parts) == 4 else None
    except ValueError:
        return None


def _game(target: str) -> Binding:
    exe, title, name = GAMES[target]
    open_windows = bindings()
    # The executable decides. The title only helps when Windows hides the executable's name.
    matches = [b for b in open_windows if b.exe.lower() == exe]
    if not matches:
        matches = [b for b in open_windows if not b.exe and b.label.lower().endswith(title)]
    if not matches:
        raise SourceUnavailable(name + " isn't open. Start it, then try again.")
    if len({b.pid for b in matches}) > 1:
        raise SourceUnavailable("%s is open more than once. Pick its window from the list." % name)
    best = max(matches, key=lambda b: size(b.hwnd)[0] * size(b.hwnd)[1])  # not one of its small side windows
    return Binding(**{**best.__dict__, "game": True})


def resolve(target: str, choice: str = "") -> Binding:
    """The one window a choice means. Raises SourceUnavailable rather than taking a different source.

    target: screen | uefn | fortnite | window. choice: a binding id from :func:`bindings`, or a title.
    """
    if target == "screen":
        return SCREEN
    choice = str(choice or "").strip()
    if target == "window" and not choice:
        raise SourceUnavailable(EMPTY)
    if target not in ("window", *GAMES):
        raise SourceUnavailable("Choose a screen, a window, UEFN or Fortnite.")
    if not WINDOWS:
        raise SourceUnavailable(UNSUPPORTED)
    key = parse(choice)
    if key:
        made = _bind(key[0])
        if made is None or made.key != key:
            raise SourceUnavailable("That window was closed. Pick a window again.")
        return Binding(**{**made.__dict__, "game": target in GAMES or made.exe.lower() in {g[0] for g in GAMES.values()}})
    if choice.startswith(PREFIX):
        raise SourceUnavailable("That window was closed. Pick a window again.")
    if target in GAMES and choice.lower() in ("", GAMES[target][2].lower()):
        return _game(target)
    open_windows, wanted = bindings(), choice.lower()
    matches = ([b for b in open_windows if b.label.lower() == wanted]
               or [b for b in open_windows if wanted in b.label.lower()])
    if not matches:
        raise SourceUnavailable('No open window is called "%s". Pick a window again.' % choice[:80])
    if len(matches) > 1:
        raise SourceUnavailable('%d windows match "%s". Pick one from the list.' % (len(matches), choice[:80]))
    return matches[0]


def still_there(binding) -> bool:
    """Is this still the same window of the same running process? The screen always is."""
    if isinstance(binding, Binding):
        if binding.kind == "screen":
            return True
        key = binding.key
    else:
        key = parse(binding)
    if not key or not WINDOWS:
        return False
    now = _bind(key[0])
    return now is not None and now.key == key


def check(binding_id: str) -> tuple:
    """(hwnd, width, height) of a bound window ready to be captured; raises when it is lost or minimized."""
    if not still_there(binding_id):
        raise SourceUnavailable("The chosen window was closed. Pick a window again.")
    hwnd = parse(binding_id)[0]
    width, height = size(hwnd)
    if minimized(hwnd) or width < 16 or height < 16:
        raise SourceUnavailable("The chosen window is minimized. Open it, then try again.")
    return hwnd, width // 2 * 2, height // 2 * 2
