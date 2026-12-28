"""What every service has in common: requests, saved keys, checks and posting by hand.

A connector raises model.Refused / Transient only when nothing was posted for certain. Before the
one request that can make the post it calls job.asking(); anything that goes wrong after that
counts as an unknown outcome and is looked up, never repeated.
"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ..model import PRIVACY, Lost, Refused, Transient, Unsupported, scrub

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


# What the person calls a field a service does not take.
NAMES = {"title": "The title", "description": "The description", "tags": "The tags", "cover": "The cover frame", "paid": "Paid promotion",
         "synthetic": "The AI label", "made_for_kids": "Made for kids"}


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
            code, answer = exc.code, exc.headers
            if code == 429:
                raise Transient("The service asked to wait.", _retry_after(answer)) from None
            if code >= 500:
                raise lost(f"The service answered with error {code}.") from None
            try:
                return code, answer, exc.read()
            except (OSError, http.client.HTTPException):
                raise lost("The connection to the service broke.") from None
        except urllib.error.URLError as exc:
            # Refused or not found: no byte reached the service, so nothing can have posted.
            if isinstance(exc.reason, ConnectionRefusedError) or type(exc.reason).__name__ == "gaierror":
                raise Transient("The service could not be reached.") from None
            raise lost("The connection to the service broke.") from None
        except (OSError, http.client.HTTPException):
            raise lost("The service did not answer.") from None


def _retry_after(headers):
    try:
        return max(0.0, float(headers.get("Retry-After")))
    except (TypeError, ValueError):
        return None


def parse(raw) -> dict:
    try:
        value = json.loads(raw or b"{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def quote(value) -> str:
    return urllib.parse.quote(str(value), safe="")


def multipart(fields, name, filename, mime, data):
    """(content type, body) of a form with one file."""
    edge = "imk" + uuid.uuid4().hex
    out = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8") for k, v in fields.items()]
    safe = filename.replace('"', "").replace("\r", "").replace("\n", "")
    out += [f'--{edge}\r\nContent-Disposition: form-data; name="{name}"; filename="{safe}"\r\nContent-Type: {mime}\r\n\r\n'.encode("utf-8"),
            data, f"\r\n--{edge}--\r\n".encode()]
    return "multipart/form-data; boundary=" + edge, b"".join(out)


def words(row) -> str:
    """The text of a post on services without a title."""
    text = row.get("text") or {}
    return str(text.get("description") or text.get("title") or "").strip()


class HandOff:
    """The person posts it in the service's own app; Ducky hands over the file and the words."""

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

    def get_metrics(self, row):
        raise Unsupported(self.label + " does not give Ducky numbers for this post.")


class Connector(HandOff):
    """A service Ducky can post to once the person saved a key for it.

    The key is an access token, or JSON with access_token, or with client_id, client_secret and
    refresh_token where the service hands those out. ``checked`` says which official source the
    calls were compared with, and when; none was tried with a real account.
    """

    name = ""
    base = oauth = ""
    hosts = ()                 # besides base, where an upload address may point
    fields = ("description",)  # what is sent of the text
    options = ()
    privacy = ("public",)
    scopes = ()
    docs = checked = ""
    native_schedule = metrics = False
    limit = 0                  # characters the text may have
    types = ()                 # file types it takes, when not every video
    biggest = 0                # bytes
    waits = (2, 3, 5, 8, 10)   # then every 15 s
    patience = 900

    def __init__(self, get_key, http=None, sleep=time.sleep, base="", oauth="", set_key=None):
        super().__init__(self.name)
        self.get_key, self.set_key, self.http, self.sleep = get_key, set_key, http or Http(), sleep
        self.base, self.oauth = base or self.base, oauth or self.oauth
        self._fresh = None  # (saved key, access token, good until)

    # ── key ────────────────────────────────────────────────
    @property
    def secret_id(self):
        return "imk_publish_key_" + self.service

    def saved(self):
        return (self.get_key(self.secret_id) or "").strip()

    def key(self) -> dict:
        saved = self.saved()
        if not saved:
            raise Refused(f"Save your {self.label} key in Settings → Island Media Kit first.", "no_key")
        return parse(saved) if saved.startswith("{") else dict(access_token=saved)

    def ready(self):
        return bool(self.saved())

    def secrets(self):
        saved = self.saved()
        return [str(v) for v in parse(saved).values()] + [saved] + ([self._fresh[1]] if self._fresh else [])

    def expired(self):
        return Refused(f"{self.label} no longer accepts the saved key. Connect the account again.", "auth_expired")

    def token(self):
        saved, key = self.saved(), self.key()
        if not (key.get("refresh_token") and self.oauth):
            if not key.get("access_token"):
                raise self.expired()
            return key["access_token"]
        if self._fresh and self._fresh[0] == saved and self._fresh[2] > time.monotonic():
            return self._fresh[1]
        head, form = self.renewal(key)
        status, _, raw = self.http("POST", self.oauth, {"Content-Type": "application/x-www-form-urlencoded", **head},
                                   urllib.parse.urlencode(dict(form, refresh_token=key["refresh_token"], grant_type="refresh_token")).encode())
        got = parse(raw)
        if status != 200 or not got.get("access_token"):
            if self.saved() != saved:
                return self.token()  # another part of Ducky renewed it meanwhile
            raise self.expired()
        if self.set_key and got.get("refresh_token") not in (None, "", key["refresh_token"]):
            saved = json.dumps(dict(key, refresh_token=got["refresh_token"]))
            self.set_key(self.secret_id, saved)  # the old one may be good only once
        self._fresh = (saved, got["access_token"], time.monotonic() + float(got.get("expires_in") or 3600) - 120)
        return self._fresh[1]

    def renewal(self, key):
        """(headers, form fields) that name the app when a token is renewed."""
        return {}, dict(client_id=key.get("client_id", ""), client_secret=key.get("client_secret", ""))

    # ── requests ───────────────────────────────────────────
    def headers(self):
        return {"Authorization": "Bearer " + self.token()}

    def call(self, method, path, body=None, params=None, posts=False, headers=None):
        """(answer, headers) of a JSON request; everything but 2xx is refused."""
        url = path if path.startswith("http") else self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        head = {**self.headers(), **(headers or {})}
        if body is not None:
            head["Content-Type"] = "application/json; charset=UTF-8"
        status, got, raw = self.http(method, url, head, None if body is None else json.dumps(body).encode("utf-8"), posts)
        if not 200 <= status < 300:
            raise self.refuse(status, raw)
        return parse(raw), got

    def refuse(self, status, raw):
        got = parse(raw)
        error = got.get("error") if isinstance(got.get("error"), dict) else {}
        said = error.get("message") or got.get("message") or got.get("detail") or got.get("title") or f"error {status}"
        if status == 401:
            return self.expired()
        return Refused(f"{self.label} turned it down: " + scrub(said, self.secrets()), str(error.get("code") or status))

    def trusted(self, url):
        """An upload address the service gave, if it is the service's own."""
        there, home = urllib.parse.urlsplit(str(url or "")), urllib.parse.urlsplit(self.base)
        host = there.hostname or ""
        if (there.scheme, there.netloc) == (home.scheme, home.netloc) or (
                there.scheme == "https" and any(host == h or host.endswith("." + h) for h in self.hosts)):
            return url
        raise Refused(f"{self.label} answered with an upload address Ducky does not trust.", "bad_session")

    def wait_for(self, job, look):
        """look() until it answers something; a service that never gets ready has not posted."""
        spent = 0
        for step in range(10000):
            got = look()
            if got is not None:
                return got
            pause = self.waits[step] if step < len(self.waits) else 15
            spent += pause
            if spent > self.patience:
                raise Transient(f"{self.label} is still working on the file.")
            self.sleep(pause)
            job.alive()

    # ── checks ─────────────────────────────────────────────
    def capabilities(self):
        return dict(direct=True, native_schedule=self.native_schedule, metrics=self.metrics, privacy=list(self.privacy or PRIVACY),
                    key_saved=self.ready(), key_id=self.secret_id, scopes=list(self.scopes), docs=self.docs, checked=self.checked)

    def validate(self, row):
        text, options, found = row.get("text") or {}, row.get("options") or {}, []

        def add(level, field, said, **more):
            found.append(dict(level=level, field=field, text=said, **more))
        if self.privacy and row.get("privacy") not in self.privacy:
            add("block", "privacy", f"Posts on {self.label} are public. Choose public." if self.privacy == ("public",)
                else "Choose who can see it: public, unlisted or private.")
        if not row["file"]["mime"].startswith("video/"):
            add("block", "file", f"Ducky sends only videos to {self.label}. Post a picture by hand.")
        elif self.types and row["file"]["mime"] not in self.types:
            add("block", "file", f"{self.label} does not take this kind of video. Export it as MP4.")
        if self.biggest and row["file"]["bytes"] > self.biggest:
            add("block", "file", f"The file is bigger than {self.label} takes ({self.biggest // 1_000_000} MB).")
        if row["mode"] == "native" and not self.native_schedule:
            add("block", "mode", f"Ducky can't schedule inside {self.label}. Let Ducky send it at the time instead.")
        if self.limit and len(words(row)) > self.limit:
            add("review", "description", f"The text may be too long: {self.label} takes about {self.limit} characters.")
        skipped = [k for k, v in text.items() if v and k not in self.fields] + [k for k, v in options.items() if v and k not in self.options]
        for name in skipped:
            if name == "title" and words(row) == str(text["title"]).strip():
                continue  # the title is the text
            add("review", name, f"{NAMES.get(name, name)}: not sent to {self.label}. Set it there yourself.", left_out=True)
        return found + self.more_checks(row, text, options)

    def more_checks(self, row, text, options):
        return []
