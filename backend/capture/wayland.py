"""Wayland screen capture: xdg-desktop-portal ScreenCast -> PipeWire -> GStreamer -> ffmpeg.

Wayland gives clients no screen pixels, so ffmpeg's x11grab sees nothing. A command names
the screen as ``pipewire-feed:<fps>:<types>``; :func:`popen` opens a portal session for it
(the person picks a screen once, a ``persist_mode=2`` restore token keeps later starts
silent) and pipes ``gst-launch-1.0 pipewiresrc ... ! y4menc`` into ffmpeg as ``pipe:<fd>``.
A command without that input is started exactly as before.
"""
from __future__ import annotations

import os
import subprocess
import threading
import uuid
from pathlib import Path

FEED_PREFIX = "pipewire-feed:"
MONITOR, WINDOW = 1, 2  # ScreenCast source types
NO_PORTAL = ("Wayland screen capture needs xdg-desktop-portal: install xdg-desktop-portal-gnome or -kde, "
             "or log in to an X11 session.")
NO_GST = "Wayland screen capture needs GStreamer's PipeWire plugin: install gstreamer1.0-pipewire."


class PortalUnavailable(OSError):
    """No ScreenCast portal (or no GStreamer to read its stream): the message says what to install."""


def is_wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"


def feed_url(fps, types=MONITOR) -> str:
    return "%s%d:%d" % (FEED_PREFIX, int(fps), int(types))


def video_input(fps, types=MONITOR) -> list:
    # ponytail: always through GStreamer; mainline ffmpeg has no PipeWire input device to prefer.
    return ["-thread_queue_size", "512", "-f", "yuv4mpegpipe", "-i", feed_url(fps, types)]


def _token_path(types) -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / "UEFN-Ducky" / ("imk-screencast-token-%d" % int(types))


def _portal_bus():
    try:
        from frontend.native_capture import PortalBus  # Ducky's ScreenCast client (jeepney)

        return PortalBus()
    except Exception as exc:  # no Ducky, no session bus or no jeepney: no portal to ask
        raise PortalUnavailable(NO_PORTAL) from exc


def open_stream(types=MONITOR, bus=None, token_path=None):
    """(bus, pipewire fd, node id) of a started ScreenCast session; the bus keeps it alive."""
    bus = bus if bus is not None else _portal_bus()
    token_file = Path(token_path or _token_path(types))
    try:
        session = bus.request("CreateSession", {"session_handle_token": "imk" + uuid.uuid4().hex[:12]})["session_handle"]
        opts = {"types": int(types), "multiple": False, "cursor_mode": 2, "persist_mode": 2}
        try:
            token = token_file.read_text(encoding="utf-8").strip()
        except OSError:
            token = ""
        if token:
            opts["restore_token"] = token
        bus.request("SelectSources", session, opts)
        started = bus.request("Start", session, "", {})
    except PermissionError as exc:
        raise PortalUnavailable("Screen recording was cancelled in the screen picker.") from exc
    except (OSError, KeyError) as exc:
        raise PortalUnavailable(NO_PORTAL) from exc
    if started.get("restore_token"):  # single use: every start hands back a new one
        try:
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(str(started["restore_token"]), encoding="utf-8")
            os.chmod(token_file, 0o600)
        except OSError:
            pass  # ponytail: no token saved = the picker shows again next time, nothing lost
    streams = started.get("streams") or []
    if not streams:
        raise PortalUnavailable(NO_PORTAL)
    return bus, bus.open_pipewire_remote(session), int(streams[0][0])


def gst_command(fd, node, fps, out_fd) -> list:
    return ["gst-launch-1.0", "-q", "pipewiresrc", "fd=%d" % fd, "path=%d" % node, "do-timestamp=true",
            "!", "videoconvert", "!", "videorate", "!", "video/x-raw,format=I420,framerate=%d/1" % fps,
            "!", "y4menc", "!", "fdsink", "fd=%d" % out_fd, "sync=false"]


class Feed:
    """One portal session and the gst-launch that turns its PipeWire stream into Y4M on a pipe."""

    def __init__(self, fps, types=MONITOR, bus=None, spawn=subprocess.Popen, token_path=None):
        self.bus, pw_fd, node = open_stream(types, bus, token_path)
        self.read_fd, write_fd = os.pipe()
        try:
            self.gst = spawn(gst_command(pw_fd, node, fps, write_fd), pass_fds=(pw_fd, write_fd),
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            os.close(self.read_fd)
            self._close_bus()
            raise PortalUnavailable(NO_GST) from exc
        finally:
            os.close(write_fd)
            os.close(pw_fd)

    def _close_bus(self):
        conn = getattr(self.bus, "_conn", None)  # closing the connection ends the portal session
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass

    def close(self):
        try:
            if self.gst.poll() is None:
                self.gst.terminate()
                self.gst.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.gst.kill()
        self._close_bus()


def popen(cmd, feed_factory=Feed, spawn=subprocess.Popen, **kwargs):
    """``(process, feed)``: ``subprocess.Popen(cmd, **kwargs)`` and None when cmd has no PipeWire feed;
    otherwise a fresh Feed for it, its pipe handed to ffmpeg as ``pipe:<fd>``. Close the feed after.
    A bound window or a sound input (feed.py) is opened here too, at every start and reconnect."""
    from . import feed as windows_feed
    if windows_feed.needed(cmd):
        return windows_feed.popen(cmd, spawn, **kwargs)
    at = next((i for i, a in enumerate(cmd) if str(a).startswith(FEED_PREFIX)), None)
    if at is None:
        return spawn(cmd, **kwargs), None
    fps, types = (int(x) for x in str(cmd[at])[len(FEED_PREFIX):].split(":"))
    feed = feed_factory(fps, types)
    argv = list(cmd)
    argv[at] = "pipe:%d" % feed.read_fd
    try:
        proc = spawn(argv, pass_fds=(feed.read_fd,), **kwargs)
    except BaseException:
        feed.close()
        raise
    finally:
        os.close(feed.read_fd)  # ffmpeg holds its own copy
    if types == WINDOW and getattr(feed, "gst", None) is not None:
        threading.Thread(target=_end_with_window, args=(feed.gst, proc), name="imk-window-end", daemon=True).start()
    return proc, feed


def _end_with_window(gst, proc):
    """The picked window went away: end the capture, so no sound goes on without its picture."""
    gst.wait()
    if proc.poll() is None:
        proc.terminate()
