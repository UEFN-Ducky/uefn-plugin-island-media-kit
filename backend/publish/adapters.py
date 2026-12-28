"""How a post reaches a service: directly (YouTube) or by hand in the service's own app (all).

Adapters raise model.Refused / Transient only when nothing was posted for certain. Before the
one request that can make the post, an adapter calls job.asking(); anything that goes wrong
after that counts as an unknown outcome.
"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .model import PRIVACY, Lost, Refused, Transient, Unsupported, scrub, seconds

# Where the person posts by hand.
SERVICES = {
    "youtube": ("YouTube", "https://studio.youtube.com/"),
    "tiktok": ("TikTok", "https://www.tiktok.com/upload"),
    "instagram": ("Instagram", "https://www.instagram.com/"),
    "facebook": ("Facebook", "https://www.facebook.com/"),
    "threads": ("Threads", "https://www.threads.net/"),
    "x": ("X", "https://x.com/compose/post"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com/feed/"),
    "pinterest": ("Pinterest", "https://www.pinterest.com/pin-creation-tool/"),
    "snapchat": ("Snapchat", "https://my.snapchat.com/"),
    "bluesky": ("Bluesky", "https://bsky.app/"),
    "mastodon": ("Mastodon", ""),
    "reddit": ("Reddit", "https://www.reddit.com/submit"),
    "discord": ("Discord", "https://discord.com/app"),
    "vimeo": ("Vimeo", "https://vimeo.com/upload"),
    "steam": ("Steam", "https://partner.steamgames.com/"),
}
SECRET_IDS = {"youtube": "imk_publish_key_youtube"}
CHUNK = 8 * 1024 * 1024  # YouTube wants multiples of 256 KiB


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # a token never follows a redirect to another host


class Http:
    """One request, with its failure sorted into 'not posted' or 'may have posted'."""

    def __init__(self, timeout=60):
        self.timeout = timeout
        self.opener = urllib.request.build_opener(_NoRedirect())

    def __call__(self, method, url, headers=None, body=None, posts=False):
        """(status, headers, bytes) for every answer below 500 except 429."""
        lost = Lost if posts else Transient
        req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with self.opener.open(req, timeout=self.timeout) as res:
                return res.status, res.headers, res.read()
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            if exc.code == 429:
                raise Transient("The service asked to wait.", _retry_after(exc.headers)) from None
            if exc.code >= 500:
                raise lost(f"The service answered with error {exc.code}.") from None
            return exc.code, exc.headers, raw
        except urllib.error.URLError as exc:
            # Refused or not found: no byte reached the service, so nothing can have posted.
            if isinstance(exc.reason, (ConnectionRefusedError,)) or type(exc.reason).__name__ == "gaierror":
                raise Transient("The service could not be reached.") from None
            raise lost("The connection to the service broke.") from None
        except (OSError, http.client.HTTPException):
            raise lost("The service did not answer.") from None


def _retry_after(headers):
    try:
        return max(0.0, float(headers.get("Retry-After")))
    except (TypeError, ValueError):
        return None


def _json(raw) -> dict:
    try:
        value = json.loads(raw or b"{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


class HandOff:
    """The person posts it in the service's own app; Ducky hands over the file and the words."""

    direct = native_schedule = False
    fields = None  # every field is handed over as it is

    def __init__(self, service):
        self.service = service
        self.label, self.url = SERVICES[service]

    def ready(self):
        return True

    def capabilities(self):
        return dict(direct=False, native_schedule=False, metrics=False, privacy=list(PRIVACY), key_saved=False)

    def inspect_account(self):
        raise Unsupported("Ducky is not connected to an account on " + self.label + ".")

    def validate(self, row):
        if row["mode"] == "native":
            return [dict(level="block", field="mode", text=f"Ducky can't schedule inside {self.label}. Pick a reminder instead.")]
        return []

    def handoff(self, row):
        return dict(url=self.url, file=row["file"]["path"], text=row.get("text") or {}, options=row.get("options") or {},
                    note=f"Post the file on {self.label} yourself, then press “I posted it”.")

    def reconcile(self, row, job):
        return dict(found=None, note="Only you can see whether it was posted.")

    def get_status(self, row):
        raise Unsupported("Ducky can't read posts on " + self.label + ".")

    get_metrics = get_status


class YouTube(HandOff):
    """videos.insert through a resumable upload. The last piece of the file makes the video.

    The saved key is an access token, or JSON {client_id, client_secret, refresh_token} with the
    scopes youtube.upload and youtube.readonly; nothing here can delete videos or spend money.
    """

    direct = native_schedule = True
    fields = ("title", "description", "tags", "language")
    options = ("made_for_kids", "synthetic", "category", "notify")

    def __init__(self, get_key, http=None, base="https://www.googleapis.com", oauth="https://oauth2.googleapis.com/token", chunk=CHUNK):
        super().__init__("youtube")
        self.get_key, self.http = get_key, http or Http()
        self.base, self.oauth, self.chunk = base, oauth, chunk
        self._fresh = None  # (saved key, access token, good until)

    # ── account ────────────────────────────────────────────
    def _saved(self):
        return (self.get_key(SECRET_IDS["youtube"]) or "").strip()

    def ready(self):
        return bool(self._saved())

    def secrets(self):
        saved, out = self._saved(), []
        out += [str(v) for v in _json(saved).values()] or [saved]
        return out + ([self._fresh[1]] if self._fresh else [])

    def _token(self):
        saved = self._saved()
        if not saved:
            raise Refused("Save your YouTube key in Settings → Island Media Kit first.", "no_key")
        if not saved.startswith("{"):
            return saved
        if self._fresh and self._fresh[0] == saved and self._fresh[2] > time.monotonic():
            return self._fresh[1]
        key = _json(saved)
        body = urllib.parse.urlencode(dict(client_id=key.get("client_id", ""), client_secret=key.get("client_secret", ""),
                                           refresh_token=key.get("refresh_token", ""), grant_type="refresh_token")).encode()
        status, _, raw = self.http("POST", self.oauth, {"Content-Type": "application/x-www-form-urlencoded"}, body)
        got = _json(raw)
        if status != 200 or not got.get("access_token"):
            raise Refused("YouTube no longer accepts the saved key. Connect the account again.", "auth_expired")
        self._fresh = (saved, got["access_token"], time.monotonic() + float(got.get("expires_in") or 3600) - 120)
        return self._fresh[1]

    def _refuse(self, status, raw):
        error = _json(raw).get("error")
        error = error if isinstance(error, dict) else {}
        reason = str(((error.get("errors") or [{}])[0] or {}).get("reason") or "")
        said = scrub(error.get("message") or f"error {status}", self.secrets())
        if status == 401:
            return Refused("YouTube no longer accepts the saved key. Connect the account again.", "auth_expired")
        if reason in ("rateLimitExceeded", "userRateLimitExceeded"):
            return Transient("YouTube asked to wait.")
        if reason in ("quotaExceeded", "uploadLimitExceeded"):
            return Refused("YouTube's upload limit for today is used up. Try again tomorrow.", "quota")
        return Refused("YouTube turned it down: " + said, reason or "refused")

    def _get(self, path, **params):
        status, _, raw = self.http("GET", f"{self.base}/youtube/v3/{path}?{urllib.parse.urlencode(params)}",
                                   {"Authorization": "Bearer " + self._token()})
        if status != 200:
            raise self._refuse(status, raw)
        return _json(raw).get("items") or []

    def inspect_account(self):
        items = self._get("channels", part="snippet,contentDetails", mine="true")
        if not items:
            raise Refused("This Google account has no YouTube channel.", "no_channel")
        one = items[0]
        return dict(id=str(one.get("id") or ""), name=str((one.get("snippet") or {}).get("title") or ""),
                    uploads=((one.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads") or "")

    def capabilities(self):
        return dict(direct=True, native_schedule=True, metrics=True, privacy=list(PRIVACY), key_saved=self.ready())

    # ── checks ─────────────────────────────────────────────
    def validate(self, row):
        text, options, found = row.get("text") or {}, row.get("options") or {}, []
        block = lambda field, words: found.append(dict(level="block", field=field, text=words))
        title = str(text.get("title") or "")
        if not title.strip():
            block("title", "YouTube needs a title.")
        if len(title) > 100 or "<" in title or ">" in title:
            block("title", "A YouTube title has at most 100 characters and no < or >.")
        if len(str(text.get("description") or "").encode("utf-8")) > 5000:
            block("description", "The description is longer than YouTube takes (5,000 bytes).")
        if row.get("privacy") not in PRIVACY:
            block("privacy", "Choose who can see it: public, unlisted or private.")
        if not isinstance(options.get("made_for_kids"), bool):
            block("made_for_kids", "Say whether the video is made for kids; YouTube asks every time.")
        if not row["file"]["mime"].startswith("video/"):
            block("file", "YouTube takes videos, not pictures.")
        if row["mode"] == "native" and row.get("privacy") != "public":
            block("privacy", "A video YouTube publishes later becomes public. Choose public, or let Ducky send it.")
        for name in [k for k, v in text.items() if v and k not in self.fields] + [k for k, v in options.items() if v and k not in self.options]:
            found.append(dict(level="review", field=name, text=f"“{name}” is not sent. Add it in YouTube Studio after posting."))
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
        return dict(snippet=snippet, status=status)

    def _session_state(self, url, size):
        """('done', video) | ('open', next byte) | ('gone', None): what became of an upload."""
        status, headers, raw = self.http("PUT", url, {"Content-Length": "0", "Content-Range": f"bytes */{size}"}, b"")
        if status in (200, 201):
            return "done", _json(raw)
        if status == 308:
            got = str(headers.get("Range") or "")
            return "open", int(got.rsplit("-", 1)[1]) + 1 if "-" in got else 0
        if status in (404, 410):
            return "gone", None
        raise self._refuse(status, raw)

    def send(self, row, job):
        """The receipt of the new video. Continues an upload that was cut off."""
        size, url, offset = row["file"]["bytes"], job.session(), 0
        if url:
            state, got = self._session_state(url, size)
            if state == "done":
                return self._receipt(got)
            if state == "open":
                offset = got
                if offset >= size:
                    job.asking()
                    raise Lost("YouTube has the whole file and has not answered yet.")
            else:
                url = ""
        if not url:
            notify = "false" if (row.get("options") or {}).get("notify") is False else "true"
            status, headers, raw = self.http(
                "POST", f"{self.base}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers={notify}",
                {"Authorization": "Bearer " + self._token(), "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": row["file"]["mime"]},
                json.dumps(self._body(row)).encode("utf-8"))
            if status != 200:
                raise self._refuse(status, raw)
            url = str(headers.get("Location") or "")
            home, there = urllib.parse.urlsplit(self.base), urllib.parse.urlsplit(url)
            if (there.scheme, there.netloc) != (home.scheme, home.netloc):
                raise Refused("YouTube answered with an upload address Ducky does not trust.", "bad_session")
            job.session(url)
        with open(row["file"]["path"], "rb") as fh:
            while True:
                job.progress(offset / size if size else 0)
                fh.seek(offset)
                piece = fh.read(self.chunk)
                last = offset + len(piece) >= size
                if last:
                    job.asking()
                status, headers, raw = self.http(
                    "PUT", url, {"Content-Length": str(len(piece)), "Content-Type": row["file"]["mime"],
                                 "Content-Range": f"bytes {offset}-{offset + len(piece) - 1}/{size}"}, piece, posts=last)
                if status in (200, 201):
                    return self._receipt(_json(raw))
                if status != 308:
                    raise self._refuse(status, raw)
                got = str(headers.get("Range") or "")
                kept = int(got.rsplit("-", 1)[1]) + 1 if "-" in got else 0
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
        """Whether the post is out there: found = receipt | False (certainly not) | None (can't tell)."""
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
        since = seconds(row["attempts"][0]["started"]) - 300 if row.get("attempts") else 0
        ids = [((i.get("contentDetails") or {}).get("videoId") or "") for i in
               self._get("playlistItems", part="contentDetails", playlistId=account["uploads"], maxResults="50")]
        videos = self._get("videos", part="snippet,status,fileDetails", id=",".join(i for i in ids if i)) if any(ids) else []
        same = [v for v in videos if (v.get("snippet") or {}).get("title") == row["text"]["title"]
                and seconds((v.get("snippet") or {}).get("publishedAt") or "1970-01-01T00:00:00Z") >= since]
        sure = [v for v in same if str((v.get("fileDetails") or {}).get("fileSize") or "") == str(size)]
        if len(sure) == 1:
            return dict(found=self._receipt(sure[0]), note="Found on the channel: same title and file size.")
        if same:
            return dict(found=None, note="The channel has a new video with this title. Check whether it is this one.",
                        candidates=["https://www.youtube.com/watch?v=" + str(v.get("id")) for v in same])
        return dict(found=None, note="Not on the channel's list yet. New videos can take a while to show up.")

    def get_status(self, row):
        """('processing' | 'published' | 'scheduled' | 'failed' | 'missing', receipt changes, words)."""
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
        return [dict(name=name, value=int(stats[source]) if source in stats else None, source="youtube." + source, meaning=meaning)
                for name, source, meaning in (("Views", "viewCount", "Views as YouTube counts them"),
                                              ("Likes", "likeCount", "Likes; missing when the channel hides them"),
                                              ("Comments", "commentCount", "Comments; missing when comments are off"))]


def build_adapters(get_key) -> dict:
    return {"youtube": YouTube(get_key)}


def account_name(value) -> dict:
    """The account the person names for a post they make by hand."""
    name = str((value or {}).get("name") if isinstance(value, dict) else value or "").strip()[:80]
    return dict(id="named:" + name.lower() if name else "", name=name)


def left_out(checks) -> list:
    return [c["field"] for c in checks if c["level"] == "review"]
