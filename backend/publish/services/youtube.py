"""YouTube: videos.insert through a resumable upload. The last piece of the file makes the video.

Nothing here can delete videos or spend money.
"""
from __future__ import annotations

import json

from ..model import PRIVACY, Lost, Refused, Transient, scrub, seconds
from .base import Connector, parse

CHUNK = 8 * 1024 * 1024  # YouTube wants multiples of 256 KiB


def _kept(headers) -> int:
    """How many bytes of the file the service has."""
    got = str(headers.get("Range") or "")
    return int(got.rsplit("-", 1)[1]) + 1 if "-" in got else 0


class YouTube(Connector):
    name = "youtube"
    base, oauth = "https://youtube.googleapis.com", "https://oauth2.googleapis.com/token"
    hosts = ("googleapis.com",)
    fields = ("title", "description", "tags", "language")
    options = ("made_for_kids", "synthetic", "paid", "category", "notify")
    privacy = PRIVACY
    scopes = ("youtube.upload", "youtube.readonly")
    docs = "https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol"
    checked = "Compared on 2026-12-28 with Google's API definition (revision 20261204) and its Python client."
    native_schedule = metrics = True
    chunk = CHUNK

    def refuse(self, status, raw):
        error = parse(raw).get("error")
        error = error if isinstance(error, dict) else {}
        reason = str(((error.get("errors") or [{}])[0] or {}).get("reason") or "")
        if status == 401:
            return self.expired()
        if reason in ("rateLimitExceeded", "userRateLimitExceeded"):
            return Transient("YouTube asked to wait.")
        if reason in ("quotaExceeded", "uploadLimitExceeded"):
            return Refused("YouTube's upload limit for today is used up. Try again tomorrow.", "quota")
        return Refused("YouTube turned it down: " + scrub(error.get("message") or f"error {status}", self.secrets()), reason or "refused")

    def _get(self, path, **params):
        return self.call("GET", "/youtube/v3/" + path, params=params)[0].get("items") or []

    def inspect_account(self):
        items = self._get("channels", part="snippet,contentDetails", mine="true")
        if not items:
            raise Refused("This Google account has no YouTube channel.", "no_channel")
        one = items[0]
        return dict(id=str(one.get("id") or ""), name=str((one.get("snippet") or {}).get("title") or ""),
                    uploads=((one.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") or "")

    def more_checks(self, row, text, options):
        found, title = [], str(text.get("title") or "")
        block = lambda field, said: found.append(dict(level="block", field=field, text=said))
        if not title.strip():
            block("title", "YouTube needs a title.")
        if len(title) > 100 or "<" in title or ">" in title:
            block("title", "A YouTube title has at most 100 characters and no < or >.")
        if len(str(text.get("description") or "").encode("utf-8")) > 5000:
            block("description", "The description is longer than YouTube takes (5,000 bytes).")
        if not isinstance(options.get("made_for_kids"), bool):
            block("made_for_kids", "Say whether the video is made for kids; YouTube asks every time.")
        if row["mode"] == "native" and row.get("privacy") != "public":
            block("privacy", "A video YouTube publishes later becomes public. Choose public, or let Ducky send it.")
        return found

    # ── sending ────────────────────────────────────────────
    def _body(self, row):
        text, options = row["text"], row.get("options") or {}
        snippet = dict(title=text["title"], description=text.get("description") or "", categoryId=str(options.get("category") or "20"))
        if text.get("tags"):
            snippet["tags"] = [str(t) for t in text["tags"]]
        if text.get("language"):
            snippet["defaultLanguage"] = snippet["defaultAudioLanguage"] = text["language"]
        status = dict(privacyStatus=row["privacy"], selfDeclaredMadeForKids=options["made_for_kids"])
        if options.get("synthetic") is not None:
            status["containsSyntheticMedia"] = bool(options["synthetic"])
        if row["mode"] == "native":
            status.update(privacyStatus="private", publishAt=row["at"])
        body = dict(snippet=snippet, status=status)
        if options.get("paid") is not None:
            body["paidProductPlacementDetails"] = dict(hasPaidProductPlacement=bool(options["paid"]))
        return body

    def _session_state(self, url, size):
        """('done', video) | ('open', next byte) | ('gone', None): what became of an upload."""
        status, headers, raw = self.http("PUT", url, {**self.headers(), "Content-Length": "0", "Content-Range": f"bytes */{size}"}, b"")
        if status in (200, 201):
            return "done", parse(raw)
        if status == 308:
            return "open", _kept(headers)
        if status in (404, 410):
            return "gone", None
        raise self.refuse(status, raw)

    def send(self, row, job):
        """The receipt of the new video. Continues an upload that was cut off."""
        size, url, offset = row["file"]["bytes"], job.session(), 0
        if url:
            state, got = self._session_state(url, size)
            if state == "done":
                return self._receipt(got)
            if state == "gone":
                url = ""
            else:
                offset = got
                if offset >= size:
                    job.asking()
                    raise Lost("YouTube has the whole file and has not answered yet.")
        if not url:
            notify = "false" if (row.get("options") or {}).get("notify") is False else "true"
            body = self._body(row)
            status, headers, raw = self.http(
                "POST", f"{self.base}/upload/youtube/v3/videos?uploadType=resumable&part={','.join(body)}&notifySubscribers={notify}",
                {**self.headers(), "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": row["file"]["mime"]},
                json.dumps(body).encode("utf-8"))
            if status != 200:
                raise self.refuse(status, raw)
            url = job.session(self.trusted(headers.get("Location")))
        with open(row["file"]["path"], "rb") as fh:
            while True:
                job.progress(offset / size if size else 0)
                fh.seek(offset)
                piece = fh.read(self.chunk)
                last = offset + len(piece) >= size
                if last:
                    job.asking()
                status, headers, raw = self.http(
                    "PUT", url, {**self.headers(), "Content-Length": str(len(piece)), "Content-Type": row["file"]["mime"],
                                 "Content-Range": f"bytes {offset}-{offset + len(piece) - 1}/{size}"}, piece, posts=last)
                if status in (200, 201):
                    return self._receipt(parse(raw))
                if status != 308:
                    raise self.refuse(status, raw)
                kept = _kept(headers)
                if last and kept >= size:
                    raise Lost("YouTube has the whole file and has not answered yet.")
                if kept <= offset:
                    raise Transient("YouTube did not keep the last piece of the file.")
                offset = kept

    def _receipt(self, video):
        vid = str((video or {}).get("id") or "")
        if not vid:
            raise Lost("YouTube took the file and gave no video id.")
        status = video.get("status") or {}
        return dict(remote_id=vid, url="https://www.youtube.com/watch?v=" + vid, visibility=status.get("privacyStatus") or "",
                    publish_at=status.get("publishAt") or "", remote_state=status.get("uploadStatus") or "uploaded")

    # ── after sending ──────────────────────────────────────
    def reconcile(self, row, job):
        size, url = row["file"]["bytes"], job.session()
        if url:
            state, got = self._session_state(url, size)
            if state == "done":
                return dict(found=self._receipt(got), note="YouTube confirmed the upload.")
            if state == "open":
                if got >= size:
                    return dict(found=None, note="YouTube has the whole file and is still working on it.")
                return dict(found=False, note="YouTube is still missing part of the file, so there is no video yet.")
        account = self.inspect_account()
        if account["id"] != (row.get("account") or {}).get("id"):
            return dict(found=None, note="The saved key belongs to another channel now.")
        ids = [((i.get("contentDetails") or {}).get("videoId") or "") for i in
               self._get("playlistItems", part="contentDetails", playlistId=account["uploads"], maxResults="50")]
        videos = self._get("videos", part="snippet,status,fileDetails", id=",".join(i for i in ids if i)) if any(ids) else []
        same = [v for v in videos if (v.get("snippet") or {}).get("title") == row["text"]["title"]
                and seconds((v.get("snippet") or {}).get("publishedAt") or "1970-01-01T00:00:00Z") >= job.since()]
        sure = [v for v in same if str((v.get("fileDetails") or {}).get("fileSize") or "") == str(size)]
        if len(sure) == 1:
            return dict(found=self._receipt(sure[0]), note="Found on the channel: same title and file size.")
        if same:
            return dict(found=None, note="The channel has a new video with this title. Check whether it is this one.",
                        candidates=["https://www.youtube.com/watch?v=" + str(v.get("id")) for v in same])
        return dict(found=None, note="Not on the channel's list yet. New videos can take a while to show up.")

    def get_status(self, row):
        items = self._get("videos", part="status,processingDetails", id=row["receipt"]["remote_id"])
        if not items:
            return "missing", {}, "The video is no longer on YouTube."
        status = items[0].get("status") or {}
        upload = status.get("uploadStatus") or ""
        changes = dict(visibility=status.get("privacyStatus") or "", publish_at=status.get("publishAt") or "", remote_state=upload)
        if upload in ("failed", "rejected", "deleted"):
            why = status.get("failureReason") or status.get("rejectionReason") or upload
            return "failed", changes, f"YouTube did not keep the video ({why})."
        if upload != "processed":
            return "processing", changes, ""
        if changes["publish_at"] and changes["visibility"] == "private":
            return "scheduled", changes, ""
        return "published", changes, ""

    def get_metrics(self, row):
        items = self._get("videos", part="statistics", id=row["receipt"]["remote_id"])
        if not items:
            raise Refused("The video is no longer on YouTube.", "missing")
        stats = items[0].get("statistics") or {}
        return [dict(name=label, value=int(stats[source]) if source in stats else None, source="youtube." + source, meaning=meaning)
                for label, source, meaning in (("Views", "viewCount", "Views as YouTube counts them"),
                                               ("Likes", "likeCount", "Likes; missing when the channel hides them"),
                                               ("Comments", "commentCount", "Comments; missing when comments are off"))]
