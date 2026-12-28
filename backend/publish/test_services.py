"""Every connector against a local stand-in: posts once, looks up a lost answer, keeps keys to itself."""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from .test_publish import T0, Data, ad, m, q

DROP = object()
KEYS = {
    "instagram": "EAAsecretinsta", "facebook": "EAAsecretuser",
    "x": json.dumps(dict(client_id="app", client_secret="x-secret-app", refresh_token="x-secret-one")),
    "bluesky": json.dumps(dict(handle="me.bsky.social", app_password="abcd-secret-pass")),
    "discord": "https://discord.com/api/webhooks/123/hook-secret-token",
}


class Fake:
    """The services, just far enough, answering as their official definitions say. ``made`` is what is really posted. ``fault`` = 'after' drops the
    answer once the post exists, 'before' drops it with nothing posted, 'never' lets the file fail."""

    def __init__(self):
        self.made, self.fault, self.files, self.seen, self.polls, self.others = [], "", {}, [], 0, []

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
        if path == "/me/accounts" and query["fields"] == ["name,access_token"]:
            assert headers["Authorization"] == "Bearer EAAsecretuser"
            return 200, dict(data=[dict(id="pg1", name="Island Page", access_token="EAAsecretpage")])
        if path == "/me/accounts":
            return 200, dict(data=[dict(), dict(instagram_business_account=dict(id="ig1", username="island"))])
        if path == "/ig1/media" and method == "POST":
            self.container = {k: v[0] for k, v in query.items()}
            assert self.container["media_type"] == "REELS" and self.container["upload_type"] == "resumable"
            return 200, dict(id="c1", uri=self.base + "/ig-upload/c1")
        if path in ("/ig-upload/c1", "/fb-upload/v1"):
            assert headers["Authorization"].startswith("OAuth ") and headers["file_size"] == str(len(body))
            self.files["meta"] = body
            return 200, dict(success=True)
        if path == "/c1":
            self.polls += 1
            code = "ERROR" if not ready else "IN_PROGRESS" if self.polls == 1 else "FINISHED"
            return 200, dict(status_code=code)
        if path == "/ig1/media_publish":
            return self.post(query["creation_id"][0], dict(id="m1"))
        if path == "/ig1/media":
            return 200, dict(data=[dict(id="m1", permalink="https://www.instagram.com/reel/abc/", caption="The shortcut", timestamp="2027-01-15T08:00:05+0000")] if self.made else self.others)
        if path == "/m1":
            return 200, dict(permalink="https://www.instagram.com/reel/abc/", like_count=3)
        if path == "/pg1/video_reels":
            assert headers["Authorization"] == "Bearer EAAsecretpage"
            if query["upload_phase"] == ["start"]:
                return 200, dict(video_id="v1")
            return self.post({k: v[0] for k, v in query.items()}, dict(success=True))
        if path == "/v1":
            phase = dict(status="complete") if self.made else dict(status="waiting")
            return 200, dict(status=dict(video_status="ready" if ready else "error", publishing_phase=phase), permalink_url="/reel/v1/")
        # X
        if path == "/2/oauth2/token":
            form = parse_qs(body.decode())
            assert headers["Authorization"] == "Basic " + base64.b64encode(b"app:x-secret-app").decode() and form["grant_type"] == ["refresh_token"]
            if form["refresh_token"] != ["x-secret-one"]:
                return 400, dict(error="invalid_request")
            return 200, dict(access_token="x-secret-access", expires_in=7200, refresh_token="x-secret-two")
        if path.startswith("/2/"):
            assert headers["Authorization"] == "Bearer x-secret-access"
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
            assert query["post.fields"] == ["created_at,attachments"]
            return 200, dict(data=[dict(id="77", attachments=dict(media_keys=["7_9"]))] if self.made else [dict(id="5")])
        if path == "/2/tweets/77":
            assert query["post.fields"] == ["public_metrics"]
            return 200, dict(data=dict(id="77", public_metrics=dict(like_count=2, repost_count=1)))
        # Bluesky
        if path == "/xrpc/com.atproto.server.createSession":
            assert data["password"] == "abcd-secret-pass"
            return 200, dict(did="did:plc:1", handle="me.bsky.social", accessJwt="jwt-secret-value", didDoc=dict(service=[]))
        if path == "/xrpc/com.atproto.server.getServiceAuth":
            assert query["lxm"] == ["com.atproto.repo.uploadBlob"] and query["aud"] == ["did:web:127.0.0.1"] and query["exp"][0].isdigit()
            return 200, dict(token="service-secret-token")
        if path == "/xrpc/app.bsky.video.uploadVideo":
            assert headers["Authorization"] == "Bearer service-secret-token"
            return 200, dict(jobStatus=dict(jobId="j1", did="did:plc:1", state="JOB_STATE_CREATED"))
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
    fake.base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    film = tmp_path / "film.mp4"
    film.write_bytes(bytes(range(250)) * 2)
    secrets, clock, data = {}, [T0], Data()
    save, adapters = lambda k, v: secrets.__setitem__(k, v) if v else secrets.pop(k, None), {}
    for cls in ad.CONNECTORS[1:]:
        more = dict(video=fake.base) if cls.name == "bluesky" else dict(oauth=fake.base + "/2/oauth2/token") if cls.name == "x" else {}
        adapters[cls.name] = cls(secrets.get, ad.Http(timeout=5), sleep=lambda s: None, base=fake.base, set_key=save, **more)
    adapters["facebook"].uploads = fake.base + "/fb-upload"
    queue = q.Queue(data, secrets.get, save,
                    adapters=adapters, now=lambda: clock[0], locks=tmp_path / "locks")

    def ready(service, **more):
        secrets["imk_publish_key_" + service] = KEYS[service]
        post = dict(service=service, text=dict(description="The shortcut"), privacy="public", **more)
        got = queue.add([post], "p1", str(film))["posts"][0]
        assert got["route"] == "direct" and got["account"]["id"], got
        return queue.approve(got["id"], got["fingerprint"])["id"]
    yield SimpleNamespace(fake=fake, queue=queue, secrets=secrets, clock=clock, data=data, film=film, ready=ready)
    queue.stop()
    server.shutdown()
    server.server_close()


LINKS = {"instagram": "instagram.com/reel/abc", "facebook": "facebook.com/reel/v1", "x": "x.com/island/status/77",
         "bluesky": "bsky.app/profile/did:plc:1/post/", "discord": "discord.com/channels/66/55/999"}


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


@pytest.mark.parametrize("service,state", [("instagram", "published"), ("facebook", "published"), ("x", "published"), ("bluesky", "published"),
                                           ("discord", "unknown")])
def test_a_lost_answer_never_posts_twice(world, service, state):
    rid = world.ready(service)
    world.fake.fault = "after"
    assert world.queue.send(rid)["state"] == state
    world.fake.fault = ""
    for _ in range(3):
        world.clock[0] += 600
        assert world.queue.retry(rid)["state"] == state
    assert len(world.fake.made) == 1


@pytest.mark.parametrize("service", ["instagram", "bluesky"])
def test_not_there_is_believed_only_after_a_while(world, service):
    rid = world.ready(service)
    world.fake.fault = "before"
    assert world.queue.send(rid)["state"] == "unknown"  # the request may still be on its way
    world.fake.fault = ""
    world.clock[0] += 600
    assert world.queue.check(rid)["state"] == "failed" and not world.fake.made
    assert world.queue.retry(rid)["state"] == "published"
    assert len(world.fake.made) == 1


@pytest.mark.parametrize("service", ["facebook", "x"])
def test_a_service_that_does_not_say_no_leaves_it_to_the_person(world, service):
    rid = world.ready(service)
    world.fake.fault = "before"
    world.queue.send(rid)
    world.fake.fault = ""
    world.clock[0] += 600
    assert world.queue.retry(rid)["state"] == "unknown" and not world.fake.made
    assert world.queue.resolve(rid, False)["state"] == "failed"
    assert world.queue.retry(rid)["state"] == "published" and len(world.fake.made) == 1


def test_another_new_instagram_post_is_shown_not_taken_for_this_one(world):
    rid = world.ready("instagram")
    world.fake.fault = "before"
    world.queue.send(rid)
    world.clock[0] += 600
    world.fake.others = [dict(id="m9", permalink="https://www.instagram.com/reel/zzz/", caption="Shortened", timestamp="2027-01-15T08:00:05+0000")]
    got = world.queue.check(rid)
    assert got["state"] == "unknown" and got["problem"]["candidates"] == ["https://www.instagram.com/reel/zzz/"]


def test_facebook_publishes_a_scheduled_post_itself(world):
    at = m.iso(T0 + 3600)
    rid = world.ready("facebook", mode="native", at=at)
    assert world.queue.send(rid)["state"] == "scheduled"
    assert world.fake.made[0]["video_state"] == "SCHEDULED" and world.fake.made[0]["scheduled_publish_time"] == str(int(T0 + 3600))
    world.clock[0] += 3601
    assert world.queue.check(rid)["state"] == "published" and len(world.fake.made) == 1


def test_x_keeps_the_renewed_key_and_sends_its_labels(world):
    rid = world.ready("x", options=dict(synthetic=True, paid=True))
    got = world.queue.send(rid)
    assert got["state"] == "published" and world.fake.made[0]["made_with_ai"] and world.fake.made[0]["paid_partnership"]
    assert json.loads(world.secrets["imk_publish_key_x"])["refresh_token"] == "x-secret-two"
    assert [p for _, p in world.fake.seen].count("/2/oauth2/token") == 1


@pytest.mark.parametrize("service", ["instagram", "x", "bluesky"])
def test_a_file_the_service_can_not_use_needs_the_person(world, service):
    rid = world.ready(service)
    world.fake.fault = "never"
    got = world.queue.send(rid)
    assert got["state"] == "needs_user" and got["problem"]["code"] == "bad_video" and not world.fake.made


def test_instagram_gets_the_chosen_cover_frame(world):
    got = world.queue.send(world.ready("instagram", options=dict(cover=2.5)))
    assert world.fake.container["thumb_offset"] == "2500" and not got["receipt"]["left_out"]


def test_settings_ask_for_exactly_the_keys_of_the_connectors():
    manifest = json.loads((Path(__file__).resolve().parents[2] / "plugin.json").read_text(encoding="utf-8"))
    section = next(s for s in manifest["contributes"]["settings.sections"] if s["id"] == "publish_keys")
    asked = [p["id"] for p in section["properties"]]
    wanted = sorted(cls(lambda name: "").secret_id for cls in ad.CONNECTORS)
    assert sorted(asked) == wanted == sorted(ad.SECRET_IDS.values()) and all(p["type"] == "secret" and p["label"] for p in section["properties"])
    assert sorted(k for k in manifest["secret_keys"] if k.startswith("imk_publish_")) == wanted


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
    assert len(direct) == 5 and all(t["checked"] and t["docs"].startswith("https://") and t["scopes"] and not t["key_saved"] for t in direct)


def test_checks_say_what_a_service_can_not_do(world):
    world.secrets["imk_publish_key_x"] = KEYS["x"]
    got = world.queue.add([dict(service="x", text=dict(title="T", description="D" * 300), privacy="private", mode="native", at=m.iso(T0 + 999))],
                          "p1", str(world.film))["posts"][0]
    levels = {c["field"]: c["level"] for c in got["checks"]}
    assert levels == dict(privacy="block", mode="block", description="review", title="review")


def test_numbers_only_where_the_service_gives_them(world):
    for service, first in (("x", dict(Likes=2, Reposts=1, Replies=None)), ("bluesky", dict(Likes=4, Replies=None)), ("instagram", dict(Likes=3, Views=None))):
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
