"""Bluesky: the key is JSON {"handle", "app_password"} (and "server" for another host).

The name of the post is chosen before it is sent, so asking for it says for certain whether it
is there, and sending it again could never make a second one.
"""
from __future__ import annotations

import json
import time
import urllib.parse

from ..model import Lost, Refused, iso
from .base import Connector, parse, words

LETTERS = "234567abcdefghijklmnopqrstuvwxyz"


def post_name(now) -> str:
    """A TID: the time in microseconds as 13 sortable letters."""
    value, out = int(now * 1_000_000) << 10, ""
    for _ in range(13):
        out, value = LETTERS[value & 31] + out, value >> 5
    return out


class Bluesky(Connector):
    name = "bluesky"
    base = "https://bsky.social"
    video = "https://video.bsky.app"
    limit, types, biggest = 300, ("video/mp4",), 300_000_000
    scopes = ("app password",)
    docs = "https://docs.bsky.app/docs/tutorials/video"
    checked = "Compared on 2026-12-28 with Bluesky's own API definitions and its video guide."
    metrics = True

    def __init__(self, get_key, http=None, sleep=time.sleep, base="", video="", set_key=None):
        super().__init__(get_key, http, sleep, base, set_key=set_key)
        self.video = video or self.video
        self._login = None  # (saved key, session, good until)

    def session(self):
        saved, key = self.saved(), self.key()
        if self._login and self._login[0] == saved and self._login[2] > time.monotonic():
            return self._login[1]
        if not key.get("handle") or not key.get("app_password"):
            raise Refused("The Bluesky key needs your handle and an app password.", "bad_key")
        server = str(key.get("server") or self.base).rstrip("/")
        if not server.startswith("https://") and server != self.base:
            raise Refused("The Bluesky server must start with https://.", "bad_key")
        status, _, raw = self.http("POST", server + "/xrpc/com.atproto.server.createSession", {"Content-Type": "application/json"},
                                   json.dumps(dict(identifier=key["handle"], password=key["app_password"])).encode())
        if status != 200:
            raise self.refuse(status, raw)
        got = parse(raw)
        home = next((s.get("serviceEndpoint") for s in (got.get("didDoc") or {}).get("service") or []
                     if str(s.get("id") or "").endswith("#atproto_pds")), "") or server
        if not str(home).startswith("https://") and home != self.base:
            raise Refused("Bluesky named a server Ducky does not trust.", "bad_session")
        one = dict(did=str(got.get("did") or ""), handle=str(got.get("handle") or ""), token=str(got.get("accessJwt") or ""), home=str(home).rstrip("/"))
        self._login = (saved, one, time.monotonic() + 1800)
        return one

    def secrets(self):
        return super().secrets() + ([self._login[1]["token"]] if self._login else [])

    def headers(self):
        return {"Authorization": "Bearer " + self.session()["token"]}

    def xrpc(self, method, name, body=None, params=None, posts=False):
        return self.call(method, self.session()["home"] + "/xrpc/" + name, body, params, posts)[0]

    def inspect_account(self):
        one = self.session()
        return dict(id=one["did"], name="@" + one["handle"])

    def _find(self, row, name):
        """The post's receipt, or None when it is certainly not there."""
        one = self.session()
        url = one["home"] + "/xrpc/com.atproto.repo.getRecord?" + urllib.parse.urlencode(
            dict(repo=row["account"]["id"], collection="app.bsky.feed.post", rkey=name))
        status, _, raw = self.http("GET", url, self.headers())
        if status == 200 and parse(raw).get("uri"):
            return self._receipt(row, name, parse(raw)["uri"])
        if parse(raw).get("error") == "RecordNotFound":
            return None
        raise self.refuse(status, raw)

    def _receipt(self, row, name, uri):
        return dict(remote_id=uri, url=f"https://bsky.app/profile/{row['account']['id']}/post/{name}", visibility="public", remote_state="posted")

    def send(self, row, job):
        name = job.note("rkey")
        if name:
            found = self._find(row, name)
            if found:
                return found
        else:
            name = job.note("rkey", post_name(job.now()))
        one, size = self.session(), row["file"]["bytes"]
        auth = self.xrpc("GET", "com.atproto.server.getServiceAuth", params=dict(
            aud="did:web:" + (urllib.parse.urlsplit(one["home"]).hostname or ""), lxm="com.atproto.repo.uploadBlob", exp=int(time.time()) + 1800)).get("token") or ""
        job.progress(0)
        with open(row["file"]["path"], "rb") as fh:
            status, _, raw = self.http("POST", f"{self.video}/xrpc/app.bsky.video.uploadVideo?" + urllib.parse.urlencode(dict(did=one["did"], name=row["id"] + ".mp4")),
                                       {"Authorization": "Bearer " + auth, "Content-Type": row["file"]["mime"], "Content-Length": str(size)}, fh if size else b"")
        got = parse(raw)
        got = got.get("jobStatus") or got
        if not got.get("jobId") and not got.get("blob"):  # "already_exists" still names the job
            raise self.refuse(status, raw)
        first = [got]

        def look():
            now = first.pop() if first else parse(self.http("GET", f"{self.video}/xrpc/app.bsky.video.getJobStatus?" + urllib.parse.urlencode(
                dict(jobId=got["jobId"])))[2]).get("jobStatus") or {}
            if now.get("state") == "JOB_STATE_FAILED" and not now.get("blob"):
                raise Refused("Bluesky could not use the video: " + str(now.get("message") or now.get("error") or "no reason given"), "bad_video")
            return now.get("blob")
        blob = self.wait_for(job, look)
        record = {"$type": "app.bsky.feed.post", "text": words(row), "createdAt": iso(job.now()),
                  "embed": {"$type": "app.bsky.embed.video", "video": blob}}
        job.asking()
        made = self.xrpc("POST", "com.atproto.repo.createRecord", dict(repo=one["did"], collection="app.bsky.feed.post", rkey=name, record=record), posts=True)
        if not made.get("uri"):
            raise Lost("Bluesky gave no address for the post.")
        return self._receipt(row, name, made["uri"])

    def reconcile(self, row, job):
        found = self._find(row, job.note("rkey"))
        if found:
            return dict(found=found, note="Bluesky has the post.")
        if job.settled():
            return dict(found=False, note="Bluesky does not have the post.")
        return dict(found=None, note="Not there yet. Look again in a few minutes.")

    def get_status(self, row):
        if self._find(row, row["receipt"]["remote_id"].rsplit("/", 1)[-1]):
            return "published", dict(visibility="public"), ""
        return "missing", {}, "The post is no longer on Bluesky."

    def get_metrics(self, row):
        posts = self.xrpc("GET", "app.bsky.feed.getPosts", params=dict(uris=row["receipt"]["remote_id"])).get("posts") or [{}]
        return [dict(name=label, value=posts[0].get(source), source="bluesky." + source, meaning=label + " as Bluesky counts them")
                for label, source in (("Likes", "likeCount"), ("Reposts", "repostCount"), ("Replies", "replyCount"), ("Quotes", "quoteCount"))]
