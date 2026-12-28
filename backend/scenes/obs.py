"""Optional: talk to an OBS that runs on this PC over its own WebSocket (protocol 5).

Only this PC, only when asked, and OBS keeps its scenes: Ducky picks one, looks at it and starts or
stops OBS's recording. It never starts an OBS stream.
"""
from __future__ import annotations

import base64
import hashlib
import json
import uuid

SECRET_ID = "imk_obs_password"
LOCAL = ("127.0.0.1", "localhost", "::1")


class ObsError(ValueError):
    pass


def answer(password: str, salt: str, challenge: str) -> str:
    def digest(text):
        return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")
    return digest(digest(password + salt) + challenge)


class Obs:
    """One short conversation; use it in a ``with`` block."""

    def __init__(self, host="127.0.0.1", port=4455, password="", timeout=5.0):
        if host not in LOCAL:
            raise ObsError("Only an OBS on this PC can be used.")
        try:
            from websockets.sync.client import connect
        except ImportError:
            raise ObsError("This Ducky cannot talk to OBS.") from None
        self.timeout = timeout
        try:
            self.socket = connect("ws://%s:%d" % ("[::1]" if host == "::1" else host, int(port)), open_timeout=timeout,
                                  close_timeout=1, max_size=32 * 1024 * 1024, proxy=None)
        except Exception:
            raise ObsError("OBS does not answer. Open OBS and turn on Tools → WebSocket Server Settings.") from None
        try:
            hello = self._take(0)
            ask = hello.get("authentication")
            say = dict(rpcVersion=1, eventSubscriptions=0)
            if ask:
                if not password:
                    raise ObsError("OBS wants its WebSocket password. Save it in Settings → Island Media Kit.")
                say["authentication"] = answer(password, ask["salt"], ask["challenge"])
            self.socket.send(json.dumps(dict(op=1, d=say)))
            try:
                self._take(2)
            except ObsError:
                raise ObsError("OBS did not accept the password.") from None
        except BaseException:
            self.close()
            raise

    def _take(self, op) -> dict:
        try:
            while True:
                got = json.loads(self.socket.recv(timeout=self.timeout))
                if got.get("op") == op:
                    return got.get("d") or {}
        except Exception as exc:
            raise ObsError("OBS stopped answering.") from exc

    def ask(self, kind, **data) -> dict:
        number = uuid.uuid4().hex
        self.socket.send(json.dumps(dict(op=6, d=dict(requestType=kind, requestId=number, requestData=data))))
        while True:
            got = self._take(7)
            if got.get("requestId") == number:
                break
        status = got.get("requestStatus") or {}
        if not status.get("result"):
            raise ObsError("OBS said no: " + str(status.get("comment") or kind)[:200])
        return got.get("responseData") or {}

    def close(self):
        try:
            self.socket.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def run(action, scene="", port=4455, password="") -> dict:
    with Obs(port=port, password=password) as obs:
        if action == "switch":
            obs.ask("SetCurrentProgramScene", sceneName=scene)
        elif action == "record_start":
            obs.ask("StartRecord")
        elif action == "record_stop":
            return dict(file=obs.ask("StopRecord").get("outputPath") or "")
        listed = obs.ask("GetSceneList")
        now = listed.get("currentProgramSceneName") or ""
        out = dict(version=obs.ask("GetVersion").get("obsVersion") or "", scene=now,
                   scenes=[s.get("sceneName") for s in reversed(listed.get("scenes") or [])],
                   streaming=bool(obs.ask("GetStreamStatus").get("outputActive")),
                   recording=bool(obs.ask("GetRecordStatus").get("outputActive")))
        if action == "preview":
            out["image"] = obs.ask("GetSourceScreenshot", sourceName=scene or now, imageFormat="jpg",
                                   imageWidth=480).get("imageData") or ""
        return out
