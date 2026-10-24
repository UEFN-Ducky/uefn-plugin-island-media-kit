"""Stream targets: YouTube, Twitch, Kick and one custom RTMP(S) server.

Stream keys live only in the app's secret store under SECRET_IDS; the target doc keeps
server and on/off. Every line that may hold an ingest URL goes through scrub().
"""
from __future__ import annotations

import re

SERVICES = {
    "youtube": dict(label="YouTube", server="rtmps://a.rtmps.youtube.com:443/live2"),
    "twitch": dict(label="Twitch", server="rtmps://live.twitch.tv:443/app"),
    # Kick shows the account's own Stream URL in its dashboard; this is the common default.
    "kick": dict(label="Kick", server="rtmps://fa723fc1b171.global-contribute.live-video.net:443/app"),
    "custom": dict(label="Custom", server=""),
}
SECRET_IDS = {name: f"imk_stream_key_{name}" for name in SERVICES}
DOC = "stream.targets"
_URL_TAIL = re.compile(r"(?i)(rtmps?://[^\s/|\]]+(?:/[^\s/|\]]+)?/)[^\s|\]'\"]+")
_SERVER = re.compile(r"(?i)^rtmps?://[^\s/]+(/[^\s]*)?$")


def scrub(text: str, keys=()) -> str:
    """Text without stream keys: known keys anywhere, and the key segment of every RTMP URL."""
    out = str(text or "")
    for key in keys:
        if key and len(key) >= 4:
            out = out.replace(key, "[key]")
    return _URL_TAIL.sub(lambda m: m.group(1) + "[key]", out)


def ingest_url(server: str, key: str) -> str:
    return server.rstrip("/") + "/" + key.strip()


class Targets:
    """Target settings in ``data`` (a dict-like doc store) and keys through get_key / set_key."""

    def __init__(self, data, get_key, set_key):
        self.data, self.get_key, self.set_key = data, get_key, set_key

    def _doc(self) -> dict:
        doc = self.data.get(DOC)
        return doc if isinstance(doc, dict) else {}

    def list(self) -> list[dict]:
        doc = self._doc()
        rows = []
        for name, spec in SERVICES.items():
            row = doc.get(name) or {}
            rows.append(dict(service=name, label=spec["label"], enabled=bool(row.get("enabled")),
                             server=row.get("server") or spec["server"],
                             has_key=bool((self.get_key(SECRET_IDS[name]) or "").strip())))
        return rows

    def set(self, service: str, enabled=None, server=None, key=None) -> dict:
        if service not in SERVICES:
            raise ValueError("Service must be youtube, twitch, kick or custom.")
        doc = self._doc()
        row = dict(doc.get(service) or {})
        if server is not None:
            server = str(server).strip()
            if server and not _SERVER.match(server):
                raise ValueError("The server must be an rtmp:// or rtmps:// address.")
            row["server"] = server
        if enabled is not None:
            row["enabled"] = bool(enabled)
        if key is not None:
            self.set_key(SECRET_IDS[service], str(key).strip())  # "" clears it
        doc[service] = row
        self.data.put(DOC, doc)
        return next(r for r in self.list() if r["service"] == service)

    def resolve(self, services=None) -> tuple[list[str], list[str], list[str]]:
        """(names, urls, keys) for the chosen (or enabled) services that have a server and a key."""
        names, urls, keys = [], [], []
        for row in self.list():
            wanted = row["service"] in services if services else row["enabled"]
            if not wanted:
                continue
            key = (self.get_key(SECRET_IDS[row["service"]]) or "").strip()
            if key and row["server"]:
                names.append(row["service"])
                urls.append(ingest_url(row["server"], key))
                keys.append(key)
        return names, urls, keys
