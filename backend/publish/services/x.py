"""X: the video is uploaded in pieces, then a post is made with it."""
from __future__ import annotations

from ..model import Lost, Refused
from .base import Connector, multipart, parse, quote, words

PIECE = 4 * 1024 * 1024


class X(Connector):
    name = "x"
    base, oauth = "https://api.x.com", ""
    limit = 280
    scopes = ("tweet.read", "tweet.write", "users.read", "media.write")
    docs = "https://docs.x.com/x-api/media/introduction"
    checked = "Not compared with X's documentation yet. Tested against a local stand-in only."
    metrics = True

    def inspect_account(self):
        me = self.call("GET", "/2/users/me")[0].get("data") or {}
        return dict(id=str(me.get("id") or ""), name="@" + str(me.get("username") or ""))

    def _url(self, row, pid):
        return f"https://x.com/{row['account']['name'].lstrip('@')}/status/{pid}"

    def send(self, row, job):
        size, mime = row["file"]["bytes"], row["file"]["mime"]
        media = self.call("POST", "/2/media/upload/initialize", dict(media_type=mime, total_bytes=size, media_category="tweet_video"))[0].get("data") or {}
        mid = str(media.get("id") or "")
        if not mid:
            raise Refused("X gave no place for the video.", "no_media")
        job.note("media_key", str(media.get("media_key") or ""))
        with open(row["file"]["path"], "rb") as fh:
            for index, offset in enumerate(range(0, size, PIECE)):
                job.progress(offset / size)
                kind, body = multipart(dict(segment_index=index), "media", row["file"]["name"], mime, fh.read(PIECE))
                status, _, raw = self.http("POST", f"{self.base}/2/media/upload/{quote(mid)}/append", {**self.headers(), "Content-Type": kind}, body)
                if not 200 <= status < 300:
                    raise self.refuse(status, raw)
        first = [self.call("POST", f"/2/media/upload/{quote(mid)}/finalize")[0].get("data") or {}]

        def look():
            got = first.pop() if first else self.call("GET", "/2/media/upload", params=dict(command="STATUS", media_id=mid))[0].get("data") or {}
            if got.get("media_key"):
                job.note("media_key", str(got["media_key"]))
            info = got.get("processing_info")
            if info and info.get("state") == "failed":
                raise Refused("X could not use the video: " + str((info.get("error") or {}).get("message") or "no reason given"), "bad_video")
            return got if not info or info.get("state") == "succeeded" else None
        self.wait_for(job, look)
        job.asking()
        post = self.call("POST", "/2/tweets", dict(text=words(row), media=dict(media_ids=[mid])), posts=True)[0].get("data") or {}
        if not post.get("id"):
            raise Lost("X gave no post id.")
        return dict(remote_id=str(post["id"]), url=self._url(row, post["id"]), visibility="public", remote_state="posted")

    def reconcile(self, row, job):
        key = job.note("media_key")
        posts = self.call("GET", f"/2/users/{quote(row['account']['id'])}/tweets",
                          params={"max_results": "20", "tweet.fields": "created_at,attachments"})[0].get("data") or []
        for post in posts:
            if key and key in ((post.get("attachments") or {}).get("media_keys") or []):
                return dict(found=dict(remote_id=str(post["id"]), url=self._url(row, post["id"]), visibility="public", remote_state="posted"),
                            note="Found on the account: a post with this video.")
        return dict(found=None, note="Not among the newest posts of the account. Look there before you post it again.")

    def _post(self, row):
        status, _, raw = self.http("GET", f"{self.base}/2/tweets/{quote(row['receipt']['remote_id'])}?tweet.fields=public_metrics", self.headers())
        if status != 200:
            raise self.refuse(status, raw)
        return parse(raw).get("data")

    def get_status(self, row):
        return ("published", dict(visibility="public"), "") if self._post(row) else ("missing", {}, "The post is no longer on X.")

    def get_metrics(self, row):
        stats = (self._post(row) or {}).get("public_metrics") or {}
        return [dict(name=label, value=stats.get(source), source="x." + source, meaning=label + " as X counts them")
                for label, source in (("Impressions", "impression_count"), ("Likes", "like_count"), ("Reposts", "retweet_count"),
                                      ("Replies", "reply_count"), ("Quotes", "quote_count"), ("Bookmarks", "bookmark_count"))]
