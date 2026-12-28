"""Every connector against a local stand-in: posts once, looks up a lost answer, keeps keys to itself."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from .test_publish import T0, Data, ad, m, q

DROP = object()
KEYS = {
    "instagram": "EAAsecretinsta", "facebook": "EAAsecretpage", "tiktok": "act.secrettok", "x": "xsecrettoken", "linkedin": "AQsecretlinked",
    "bluesky": json.dumps(dict(handle="me.bsky.social", app_password="abcd-secret-pass")),
    "discord": "https://discord.com/api/webhooks/123/hook-secret-token",
}


class Fake:
    """The seven services, just far enough. ``made`` is what is really posted. ``fault`` = 'after' drops the
    answer once the post exists, 'before' drops it with nothing posted, 'never' lets the file fail."""

    def __init__(self):
        self.made, self.fault, self.files, self.seen, self.polls = [], "", {}, [], 0

    def post(self, value, answer, headers=None):
        if self.fault == "before":
            return DROP
        self.made.append(value)
        return DROP if self.fault == "after" else (200, answer, headers or {})

    def __call__(self, method, path, query, headers, body):
        self.seen.append((method, path))
        data = json.loads(body) if body[:1] == b"{" else {}
        ready = self.fault != "never"
        # Meta
        if path == "/me/accounts":
            return 200, dict(data=[dict(), dict(instagram_business_account=dict(id="ig1", username="island"))])
        if path == "/ig1/media" and method == "POST":
            self.container = data
            return 200, dict(id="c1", uri=self.base + "/ig-upload/c1")
        if path in ("/ig-upload/c1", "/fb-upload/v1"):
            assert headers["Authorization"].startswith("OAuth ") and headers["file_size"] == str(len(body))
            self.files["meta"] = body
            return 200, dict(success=True)
        if path == "/c1":
            self.polls += 1
            code = "ERROR" if not ready else "PUBLISHED" if self.made else "IN_PROGRESS" if self.polls == 1 else "FINISHED"
            return 200, dict(status_code=code)
        if path == "/ig1/media_publish":
            return self.post(data["creation_id"], dict(id="m1"))
        if path == "/ig1/media":
            return 200, dict(data=[dict(id="m1", permalink="https://www.instagram.com/reel/abc/", caption="The shortcut", timestamp="2027-01-15T08:00:05+0000")] if self.made else [])
        if path == "/m1":
            return 200, dict(permalink="https://www.instagram.com/reel/abc/", like_count=3)
        if path == "/me":
            return 200, dict(id="pg1", name="Island Page")
        if path == "/pg1/video_reels":
            if data["upload_phase"] == "start":
                return 200, dict(video_id="v1", upload_url=self.base + "/fb-upload/v1")
            return self.post(data, dict(success=True))
        if path == "/v1":
            phase = dict(status="complete", publish_status="published") if self.made else dict(status="not_started")
            return 200, dict(status=dict(video_status="ready", publishing_phase=phase), permalink_url="/reel/v1/")
        # TikTok
        if path == "/v2/user/info/":
            return 200, dict(data=dict(user=dict(open_id="tt1", display_name="Driver")), error=dict(code="ok"))
        if path == "/v2/post/publish/inbox/video/init/":
            info = data["source_info"]
            assert info["total_chunk_count"] == 1 and info["chunk_size"] == info["video_size"]
            return 200, dict(data=dict(publish_id="p1", upload_url=self.base + "/tt-upload"), error=dict(code="ok"))
        if path == "/tt-upload":
            return self.post(len(body), {})
        if path == "/v2/post/publish/status/fetch/":
            status = self.tiktok if self.made else "PROCESSING_UPLOAD"
            return 200, dict(data=dict(status=status, uploaded_bytes=0), error=dict(code="ok"))
        # X
        if path == "/2/users/me":
            return 200, dict(data=dict(id="u1", username="island"))
        if path == "/2/media/upload/initialize":
            return 200, dict(data=dict(id="9", media_key="7_9"))
        if path == "/2/media/upload/9/append":
            assert b'name="segment_index"' in body and b'name="media"; filename="film.mp4"' in body
            return 200, {}
        if path == "/2/media/upload/9/finalize":
            return 200, dict(data=dict(id="9", processing_info=dict(state="pending")))
        if path == "/2/media/upload":
            return 200, dict(data=dict(processing_info=dict(state="succeeded" if ready else "failed")))
        if path == "/2/tweets" and method == "POST":
            return self.post(data, dict(data=dict(id="77")))
        if path == "/2/users/u1/tweets":
            return 200, dict(data=[dict(id="77", attachments=dict(media_keys=["7_9"]))] if self.made else [dict(id="5")])
        if path == "/2/tweets/77":
            return 200, dict(data=dict(id="77", public_metrics=dict(like_count=2)))
        # LinkedIn
        if path == "/v2/userinfo":
            return 200, dict(sub="abc", name="Sam Doe")
        if path == "/rest/videos":
            assert re.fullmatch(r"20\d{4}", headers["LinkedIn-Version"])
            if query["action"] == ["finalizeUpload"]:
                assert data["finalizeUploadRequest"]["uploadedPartIds"] == ["e1", "e2"]
                return 200, {}
            n = data["initializeUploadRequest"]["fileSizeBytes"]
            return 200, dict(value=dict(video="urn:li:video:1", uploadToken="", uploadInstructions=[
                dict(uploadUrl=self.base + "/li/1", firstByte=0, lastByte=99), dict(uploadUrl=self.base + "/li/2", firstByte=100, lastByte=n - 1)]))
        if path.startswith("/li/"):
            assert "Authorization" not in headers
            self.files["li"] = self.files.get("li", b"") + body
            return 200, {}, dict(ETag=f'"e{path[-1]}"')
        if path == "/rest/videos/urn%3Ali%3Avideo%3A1":
            return 200, dict(status="AVAILABLE" if ready else "PROCESSING_FAILED")
        if path == "/rest/posts":
            if method == "GET":
                return 403, dict(message="not allowed")
            return self.post(data, {}, {"x-restli-id": "urn:li:share:5"})
        # Bluesky
        if path == "/xrpc/com.atproto.server.createSession":
            assert data["password"] == "abcd-secret-pass"
            return 200, dict(did="did:plc:1", handle="me.bsky.social", accessJwt="jwt-secret-value", didDoc=dict(service=[]))
        if path == "/xrpc/com.atproto.server.getServiceAuth":
            assert query["lxm"] == ["com.atproto.repo.uploadBlob"]
            return 200, dict(token="service-secret-token")
        if path == "/xrpc/app.bsky.video.uploadVideo":
            assert headers["Authorization"] == "Bearer service-secret-token"
            return 200, dict(jobId="j1", state="JOB_STATE_CREATED")
        if path == "/xrpc/app.bsky.video.getJobStatus":
            return 200, dict(jobStatus=dict(jobId="j1", state="JOB_STATE_COMPLETED", blob={"$type": "blob"}) if ready else dict(state="JOB_STATE_FAILED"))
        if path == "/xrpc/com.atproto.repo.createRecord":
            return self.post(data, dict(uri=f"at://did:plc:1/app.bsky.feed.post/{data['rkey']}"))
        if path == "/xrpc/com.atproto.repo.getRecord":
            mine = [d for d in self.made if d["rkey"] == query["rkey"][0]]
            return (200, dict(uri=f"at://did:plc:1/app.bsky.feed.post/{mine[0]['rkey']}", value={})) if mine else (400, dict(error="RecordNotFound"))
        if path == "/xrpc/app.bsky.feed.getPosts":
            return 200, dict(posts=[dict(likeCount=4)])
        # Discord
        if path == "/webhooks/123/hook-secret-token":
            assert headers["User-Agent"].startswith("DiscordBot (")
            if method == "GET":
                return 200, dict(id="123", name="Clips", channel_id="55", guild_id="66")
            assert query["wait"] == ["true"] and b'"allowed_mentions": {"parse": []}' in body and b'name="files[0]"' in body
            return self.post(1, dict(id="999", channel_id="55"))
        if path == "/webhooks/123/hook-secret-token/messages/999":
            return 200, dict(id="999")
        raise AssertionError(method + " " + path)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def go(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        url = urlsplit(self.path)
        got = self.server.fake(self.command, url.path, parse_qs(url.query), self.headers, body)
        if got is DROP:
            return self.connection.close()
        raw = json.dumps(got[1]).encode()
        self.send_response(got[0])
        for k, v in (got[2] if len(got) > 2 else {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = do_PUT = go


@pytest.fixture
def world(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *a: None
    fake = server.fake = Fake()
    fake.base, fake.tiktok = f"http://127.0.0.1:{server.server_port}", "SEND_TO_USER_INBOX"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    film = tmp_path / "film.mp4"
    film.write_bytes(bytes(range(250)) * 2)
    secrets, clock, data = {}, [T0], Data()
    adapters = {}
    for cls in ad.CONNECTORS[1:]:
        more = dict(video=fake.base) if cls.name == "bluesky" else {}
        adapters[cls.name] = cls(secrets.get, ad.Http(timeout=5), sleep=lambda s: None, base=fake.base, **more)
    queue = q.Queue(data, secrets.get, lambda k, v: secrets.__setitem__(k, v) if v else secrets.pop(k, None),
                    adapters=adapters, now=lambda: clock[0], locks=tmp_path / "locks")

    def ready(service, **more):
        secrets["imk_publish_key_" + service] = KEYS[service]
        post = dict(service=service, text=dict(description="The shortcut"), privacy="" if service == "tiktok" else "public", **more)
        got = queue.add([post], "p1", str(film))["posts"][0]
        assert got["route"] == "direct" and got["account"]["id"], got
        return queue.approve(got["id"], got["fingerprint"])["id"]
    yield SimpleNamespace(fake=fake, queue=queue, secrets=secrets, clock=clock, data=data, film=film, ready=ready)
    queue.stop()
    server.shutdown()
    server.server_close()


LINKS = {"instagram": "instagram.com/reel/abc", "facebook": "facebook.com/reel/v1", "x": "x.com/island/status/77",
         "linkedin": "linkedin.com/feed/update/urn:li:share:5", "bluesky": "bsky.app/profile/did:plc:1/post/", "discord": "discord.com/channels/66/55/999"}


@pytest.mark.parametrize("service", list(LINKS))
def test_posts_once_with_a_link(world, service):
    rid = world.ready(service)
    got = world.queue.send(rid)
    assert got["state"] == "published", got["problem"]
    assert LINKS[service] in got["receipt"]["url"]
    for _ in range(2):
        world.queue.send(rid), world.queue.retry(rid), world.queue.check(rid)
    assert len(world.fake.made) == 1
    if service in ("instagram", "facebook"):
        assert world.fake.files["meta"] == world.film.read_bytes()
    if service == "linkedin":
        assert world.fake.files["li"] == world.film.read_bytes()


@pytest.mark.parametrize("service,state", [("instagram", "published"), ("facebook", "published"), ("x", "published"), ("bluesky", "published"),
                                           ("tiktok", "needs_user"), ("linkedin", "unknown"), ("discord", "unknown")])
def test_a_lost_answer_never_posts_twice(world, service, state):
    rid = world.ready(service)
    world.fake.fault = "after"
    assert world.queue.send(rid)["state"] == state
    world.fake.fault = ""
    for _ in range(3):
        world.clock[0] += 600
        assert world.queue.retry(rid)["state"] == state
    assert len(world.fake.made) == 1


@pytest.mark.parametrize("service", ["instagram", "facebook", "bluesky", "tiktok"])
def test_not_there_is_believed_only_after_a_while(world, service):
    rid = world.ready(service)
    world.fake.fault = "before"
    assert world.queue.send(rid)["state"] == "unknown"  # the request may still be on its way
    world.fake.fault = ""
    world.clock[0] += 600
    assert world.queue.check(rid)["state"] == "failed" and not world.fake.made
    assert world.queue.retry(rid)["state"] == ("needs_user" if service == "tiktok" else "published")
    assert len(world.fake.made) == 1


@pytest.mark.parametrize("service", ["instagram", "x", "linkedin", "bluesky"])
def test_a_file_the_service_can_not_use_needs_the_person(world, service):
    rid = world.ready(service)
    world.fake.fault = "never"
    got = world.queue.send(rid)
    assert got["state"] == "needs_user" and got["problem"]["code"] == "bad_video" and not world.fake.made


def test_tiktok_is_finished_in_the_app(world):
    rid = world.ready("tiktok")
    got = world.queue.send(rid)
    assert got["state"] == "needs_user" and "inbox" in got["problem"]["text"] and got["receipt"]["left_out"] == ["description"]
    with pytest.raises(ValueError):
        world.queue.cancel(rid)
    world.fake.tiktok = "PUBLISH_COMPLETE"
    assert world.queue.check(rid)["state"] == "published" and len(world.fake.made) == 1


def test_instagram_gets_the_chosen_cover_frame(world):
    got = world.queue.send(world.ready("instagram", options=dict(cover=2.5)))
    assert world.fake.container["thumb_offset"] == 2500 and not got["receipt"]["left_out"]


def test_tiktok_pieces():
    tt = __import__(ad.TikTok.__module__, fromlist=["pieces"])
    for size in (1, 5 * tt.MB, 64 * tt.MB, 65 * tt.MB, 97 * tt.MB, 1000 * tt.MB + 3):
        got = tt.pieces(size)
        assert got[0][0] == 0 and got[-1][1] == size - 1 and all(a[1] + 1 == b[0] for a, b in zip(got, got[1:]))
        assert len(got) == (1 if size <= 64 * tt.MB else size // tt.PIECE) and got[-1][1] - got[-1][0] < 128 * tt.MB


@pytest.mark.parametrize("service", list(KEYS))
def test_no_key_is_ever_stored_or_shown(world, service):
    rid = world.ready(service)
    world.queue.send(rid)
    seen = json.dumps(world.data.docs) + json.dumps(world.queue.targets()) + json.dumps(world.queue.show(world.queue.row(rid)))
    assert "secret" not in seen


def test_without_a_key_every_place_hands_over_the_file_and_text(world):
    for service in ad.SERVICES:
        got = world.queue.add([dict(service=service, account="@me", text=dict(title="T", description="D"))], "p1", str(world.film))["posts"][0]
        assert got["route"] == "by_hand"
        world.queue.approve(got["id"], got["fingerprint"])
        done = world.queue.send(got["id"])
        assert done["state"] == "needs_user" and done["handoff"]["file"] == str(world.film) and done["handoff"]["text"]["description"] == "D"
    assert not world.fake.seen
    direct = [t for t in world.queue.targets() if t["direct"]]
    assert len(direct) == 7 and all(t["checked"] and t["docs"].startswith("https://") and t["scopes"] and not t["key_saved"] for t in direct)


def test_checks_say_what_a_service_can_not_do(world):
    world.secrets["imk_publish_key_x"] = KEYS["x"]
    got = world.queue.add([dict(service="x", text=dict(title="T", description="D" * 300), privacy="private", mode="native", at=m.iso(T0 + 999))],
                          "p1", str(world.film))["posts"][0]
    levels = {c["field"]: c["level"] for c in got["checks"]}
    assert levels == dict(privacy="block", mode="block", description="review", title="review")


def test_numbers_only_where_the_service_gives_them(world):
    for service, first in (("x", dict(Likes=2, Replies=None)), ("bluesky", dict(Likes=4, Replies=None)), ("instagram", dict(Likes=3, Views=None))):
        world.fake.made.clear()
        rid = world.ready(service)
        world.queue.send(rid)
        rows = {r["name"]: r["value"] for r in world.queue.metrics(rid)["metrics"]}
        assert {k: rows[k] for k in first} == first
    rid = world.ready("discord")
    world.queue.send(rid)
    with pytest.raises(m.Unsupported):
        world.queue.metrics(rid)


def test_an_upload_address_elsewhere_is_not_used(world):
    insta = world.queue.adapters["instagram"]
    for url in ("http://evil.example/x", "https://facebook.com.evil.example/x", "http://rupload.facebook.com/x", ""):
        with pytest.raises(m.Refused):
            insta.trusted(url)
    assert insta.trusted("https://rupload.facebook.com/x")
