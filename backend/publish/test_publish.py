"""The post queue against a local mock of YouTube: a lost answer never posts twice."""
import importlib
import json
import shutil
import subprocess
import sys
import threading
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

pkg = types.ModuleType("publish_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["publish_checks"] = pkg
publish = importlib.import_module("publish_checks.publish")
ad = importlib.import_module("publish_checks.publish.services")
m = importlib.import_module("publish_checks.publish.model")
q = importlib.import_module("publish_checks.publish.queue")

TOKEN = "ya29.secret-token-value"
T0 = 1_800_000_000.0


class Data:
    def __init__(self):
        self.docs = {}

    def get(self, key):
        return json.loads(json.dumps(self.docs.get(key)))

    def items(self, prefix=""):
        return {k: self.get(k) for k in list(self.docs) if k.startswith(prefix)}

    def put(self, key, value):
        self.docs[key] = json.loads(json.dumps(value))


class Mock(ThreadingHTTPServer):
    """Just enough of YouTube. ``fault`` breaks the last piece of an upload in a chosen way."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.videos, self.sessions, self.starts = [], {}, 0
        self.channel, self.fault, self.processed, self.lists = "chan1", "", True, True
        self.base = f"http://127.0.0.1:{self.server_port}"

    def handle_error(self, *args):
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, value=None, **headers):
        raw = json.dumps(value or {}).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def drop(self):
        self.close_connection = True
        self.connection.close()

    def do_GET(self):
        s = self.server
        if self.headers.get("Authorization") != "Bearer " + TOKEN:
            return self.answer(401, dict(error=dict(message="bad token " + TOKEN)))
        if "/channels" in self.path:
            return self.answer(200, dict(items=[dict(id=s.channel, snippet=dict(title="Channel " + s.channel),
                               contentDetails=dict(relatedPlaylists=dict(uploads="UU1")))]))
        shown = s.videos if s.lists else []
        if "/playlistItems" in self.path:
            return self.answer(200, dict(items=[dict(contentDetails=dict(videoId=v["id"])) for v in shown]))
        self.answer(200, dict(items=[dict(v, statistics=dict(viewCount="12")) for v in shown if v["id"] in self.path]))

    def do_POST(self):
        s = self.server
        s.starts += 1
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if s.fault == "busy":
            return self.answer(429, Retry_After="90")
        if s.fault == "denied":
            return self.answer(403, dict(error=dict(message="no", errors=[dict(reason="forbidden")])))
        sid = f"s{s.starts}"
        s.sessions[sid] = dict(body=body, got=b"", video=None, size=int(self.headers["X-Upload-Content-Length"]))
        self.answer(200, Location=f"{s.base}/upload/{sid}?upload_id=hidden")

    def do_PUT(self):
        s, raw = self.server, self.rfile.read(int(self.headers["Content-Length"]))
        one = s.sessions.get(self.path.split("/upload/")[1].split("?")[0])
        if one is None:
            return self.answer(404)
        if raw:
            start = int(self.headers["Content-Range"].split()[1].split("-")[0])
            assert start == len(one["got"])
            last = start + len(raw) >= one["size"]
            if last and s.fault == "drop-before":
                return self.drop()
            one["got"] += raw
            if last:
                if s.fault == "refuse-last":
                    return self.answer(400, dict(error=dict(message="bad file")))
                if s.fault == "stuck":
                    return self.drop()
                n = len(s.videos) + 1
                one["video"] = dict(id=f"vid{n}", snippet=dict(title=one["body"]["snippet"]["title"], publishedAt=m.iso(T0 + 1)),
                                    status=dict(one["body"]["status"], uploadStatus="processed" if s.processed else "uploaded"),
                                    fileDetails=dict(fileSize=str(one["size"])))
                s.videos.append(one["video"])
                if s.fault == "drop-after":
                    return self.drop()
                if s.fault == "error-after":
                    return self.answer(503)
        if one["video"]:
            return self.answer(200, one["video"])
        kept = dict(Range=f"bytes=0-{len(one['got']) - 1}") if one["got"] else {}
        self.answer(308, **kept)


@pytest.fixture
def kit(tmp_path):
    server = Mock()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    film = tmp_path / "driving_shortA.mp4"
    film.write_bytes(bytes(range(256)) * 40)
    secrets, clock = {"imk_publish_key_youtube": TOKEN}, [T0]
    data = Data()

    def make():
        tube = ad.YouTube(secrets.get, ad.Http(timeout=5), base=server.base, oauth=server.base + "/token")
        tube.chunk = 4096
        return q.Queue(data, secrets.get, lambda k, v: secrets.__setitem__(k, v) if v else secrets.pop(k, None),
                       adapters={"youtube": tube}, now=lambda: clock[0], locks=tmp_path / "locks")

    k = SimpleNamespace(server=server, film=film, secrets=secrets, clock=clock, data=data, make=make, queue=make())
    yield k
    k.queue.stop()
    server.shutdown()
    server.server_close()


def tube(**more):
    return dict(service="youtube", text=dict(title="Shortcut"), options=dict(made_for_kids=False), privacy="private", **more)


def ok(k, *posts):
    got = k.queue.add(list(posts), "p1", str(k.film))
    return [k.queue.approve(p["id"], p["fingerprint"]) for p in got["posts"]]


def test_posts_once_and_keeps_a_receipt(kit):
    (post,) = ok(kit, tube())
    got = kit.queue.send(post["id"])
    assert got["state"] == "published" and got["label"] == "Posted, only you can see it"
    assert got["receipt"]["remote_id"] == "vid1" and got["receipt"]["url"].endswith("v=vid1") and got["receipt"]["account"] == "Channel chan1"
    assert kit.server.sessions["s1"]["got"] == kit.film.read_bytes()
    assert kit.queue.send(post["id"])["state"] == "published" and kit.queue.retry(post["id"])["state"] == "published"
    assert len(kit.server.videos) == 1


@pytest.mark.parametrize("fault", ["drop-after", "error-after"])
def test_lost_answer_after_success_reconciles_and_never_repeats(kit, fault):
    kit.server.fault = fault
    (post,) = ok(kit, tube())
    got = kit.queue.send(post["id"])
    assert got["state"] == "published" and got["receipt"]["remote_id"] == "vid1"
    kit.server.fault = ""
    kit.queue.send(post["id"])
    kit.queue.retry_all(post["batch"])
    assert len(kit.server.videos) == 1 and kit.server.starts == 1


def test_unknown_is_looked_up_never_repeated(kit):
    kit.server.fault = "drop-after"
    kit.server.lists = False
    (post,) = ok(kit, tube())
    real, kit.queue.adapters["youtube"]._session_state = kit.queue.adapters["youtube"]._session_state, lambda *a: ("gone", None)
    got = kit.queue.send(post["id"])
    assert got["state"] == "unknown" and got["label"] == "Not sure it posted"
    kit.server.fault = ""
    for _ in range(3):
        assert kit.queue.retry(post["id"])["state"] == "unknown"
        kit.queue.retry_all(post["batch"])
    assert len(kit.server.videos) == 1 and kit.server.starts == 1
    with pytest.raises(ValueError):
        kit.queue.edit(post["id"], dict(text=dict(title="Other")))
    with pytest.raises(ValueError):
        kit.queue.cancel(post["id"])
    kit.server.lists = True  # the channel lists it at last
    assert kit.queue.check(post["id"])["receipt"]["remote_id"] == "vid1"


def test_same_title_with_another_size_is_shown_not_assumed(kit):
    kit.server.fault = "drop-after"
    (post,) = ok(kit, tube())
    kit.queue.adapters["youtube"]._session_state = lambda *a: ("gone", None)
    send = kit.queue.adapters["youtube"].http

    def http(method, url, *a, **kw):
        status, headers, raw = send(method, url, *a, **kw)
        return status, headers, raw.replace(b'"fileSize": "10240"', b'"fileSize": "1"')
    kit.queue.adapters["youtube"].http = http
    got = kit.queue.send(post["id"])
    assert got["state"] == "unknown" and got["problem"]["candidates"] == ["https://www.youtube.com/watch?v=vid1"]


def test_cut_before_the_end_is_not_posted_and_retry_continues_the_same_upload(kit):
    kit.server.fault = "drop-before"
    (post,) = ok(kit, tube())
    got = kit.queue.send(post["id"])
    assert got["state"] == "failed" and got["problem"]["code"] == "not_posted" and not kit.server.videos
    kit.server.fault = ""
    assert kit.queue.retry(post["id"])["state"] == "published"
    assert kit.server.starts == 1 and len(kit.server.videos) == 1
    assert kit.server.sessions["s1"]["got"] == kit.film.read_bytes()


def test_whole_file_there_without_an_answer_stays_unknown(kit):
    kit.server.fault = "stuck"
    (post,) = ok(kit, tube())
    assert kit.queue.send(post["id"])["state"] == "unknown"
    assert kit.queue.retry(post["id"])["state"] == "unknown" and kit.server.starts == 1


@pytest.mark.parametrize("asked,state", [(True, "unknown"), (False, "failed")])
def test_a_sender_that_died_is_settled_by_the_next_start(kit, asked, state):
    (post,) = ok(kit, tube())
    row = kit.queue.row(post["id"])
    row.update(state="sending", attempts=[dict(n=1, started=m.iso(T0), asked=asked)])
    kit.queue.save(row)
    kit.make().tick()
    assert kit.queue.row(post["id"])["state"] == state and not kit.server.videos


def test_two_queues_cannot_send_the_same_post(kit):
    (post,) = ok(kit, tube())
    other = kit.make()
    with kit.queue.hold(post["id"]):
        with pytest.raises(q.Busy):
            other.send(post["id"])
    threads = [threading.Thread(target=lambda one=one: _quiet(one, post["id"])) for one in (kit.queue, other) * 3]
    [t.start() for t in threads]
    [t.join() for t in threads]
    other.stop()
    assert len(kit.server.videos) == 1


def _quiet(queue, rid):
    try:
        queue.send(rid)
    except q.Busy:
        pass


def test_youtube_posted_tiktok_needs_you(kit):
    a, b = ok(kit, tube(), dict(service="tiktok", account="@driver", text=dict(title="Shortcut")))
    kit.queue.send(a["id"])
    got = kit.queue.send(b["id"])
    assert got["state"] == "needs_user" and got["handoff"]["url"].startswith("https://www.tiktok.com")
    before = kit.queue.row(a["id"])["receipt"]
    kit.queue.retry_all(a["batch"])
    assert kit.queue.row(a["id"])["receipt"] == before and len(kit.server.videos) == 1
    done = kit.queue.resolve(b["id"], True, "https://www.tiktok.com/@driver/video/1")
    assert done["state"] == "published" and done["receipt"]["source"] == "person"


def test_retry_all_sends_only_the_failed_ones(kit):
    a, b = ok(kit, tube(), dict(tube(), text=dict(title="Second")))
    kit.queue.send(a["id"])
    kit.server.fault = "drop-before"
    assert kit.queue.send(b["id"])["state"] == "failed"
    kit.server.fault = ""
    kit.queue.retry_all(a["batch"])
    assert [v["snippet"]["title"] for v in kit.server.videos] == ["Shortcut", "Second"]


def test_approval_covers_exactly_what_was_seen(kit):
    got = kit.queue.add([tube()], "p1", str(kit.film))["posts"][0]
    assert kit.queue.send(got["id"])["state"] == "draft"  # not approved: not sent
    kit.queue.edit(got["id"], dict(text=dict(title="New words")))
    with pytest.raises(ValueError, match="changed since"):
        kit.queue.approve(got["id"], got["fingerprint"])
    now = kit.queue.show(kit.queue.row(got["id"]))
    assert kit.queue.approve(got["id"], now["fingerprint"])["approved"]
    kit.film.write_bytes(b"other film")
    assert kit.queue.send(got["id"])["problem"]["code"] == "file_changed"
    assert not kit.queue.row(got["id"])["approval"] and kit.server.starts == 0


def test_another_account_takes_the_approval_away(kit):
    (post,) = ok(kit, tube())
    kit.server.channel = "chan2"
    got = kit.queue.send(post["id"])
    assert got["state"] == "draft" and "Channel chan1" in got["problem"]["text"] and "Channel chan2" in got["problem"]["text"]
    assert kit.queue.edit(post["id"], dict(account=""))["account"]["id"] == "chan2" and kit.server.starts == 0


def test_same_post_twice_only_on_purpose(kit):
    (post,) = ok(kit, tube())
    twin = kit.queue.add([tube()], "p1", str(kit.film))["posts"][0]
    with pytest.raises(ValueError, match="already in the queue"):
        kit.queue.approve(twin["id"], twin["fingerprint"])
    kit.queue.send(post["id"])
    again = kit.queue.repost(post["id"])
    assert again["state"] == "draft" and not again["approved"]
    kit.queue.approve(again["id"], again["fingerprint"])
    kit.queue.send(again["id"])
    third = kit.queue.repost(again["id"])
    assert kit.queue.approve(third["id"], third["fingerprint"])["state"] == "approved"
    assert len(kit.server.videos) == 2


def test_waiting_is_bounded_and_respects_the_service(kit):
    kit.server.fault = "busy"
    (post,) = ok(kit, tube())
    got = kit.queue.send(post["id"])
    assert got["state"] == "approved" and m.seconds(got["next_try"]) >= T0 + 90
    for _ in range(3):
        kit.queue.stop(), kit.queue.stopped.clear()
        kit.clock[0] += 4000
        kit.queue.tick()
    assert kit.queue.row(post["id"])["state"] == "failed" and kit.server.starts == 4


def test_refusals_need_the_person_and_show_no_key(kit):
    (post,) = ok(kit, tube())
    kit.server.fault = "denied"
    assert kit.queue.send(post["id"])["state"] == "needs_user"
    kit.server.fault = "refuse-last"  # asked, and answered with a clear no
    assert kit.queue.retry(post["id"])["state"] == "needs_user"
    kit.secrets["imk_publish_key_youtube"] = "other-token-abc"
    assert kit.queue.retry(post["id"])["problem"]["code"] == "auth_expired"
    stored = json.dumps(kit.data.docs)
    assert TOKEN not in stored and "other-token-abc" not in stored and "upload_id" not in stored


def test_ways_to_schedule(kit):
    at = m.iso(T0 + 3600)
    native, mine, remind = ok(kit, dict(tube(mode="native", at=at), privacy="public"), dict(tube(mode="ducky", at=at), text=dict(title="B")),
                              dict(service="tiktok", account="@driver", mode="reminder", at=at))
    got = kit.queue.send(native["id"])  # goes up now, the service publishes it later
    assert got["state"] == "scheduled" and got["receipt"]["publish_at"] == at
    assert kit.queue.send(mine["id"])["state"] == "scheduled" and len(kit.server.videos) == 1
    kit.clock[0] += 3601
    kit.queue.tick()
    assert kit.queue.row(mine["id"])["state"] == "published" and kit.queue.row(remind["id"])["state"] == "needs_user"


def test_a_missed_time_is_said_not_sent_late(kit):
    (post,) = ok(kit, tube(mode="ducky", at=m.iso(T0 + 60)))
    kit.clock[0] += 7200
    kit.queue.tick()
    row = kit.queue.row(post["id"])
    assert row["state"] == "draft" and row["problem"]["code"] == "missed" and not kit.server.videos


def test_checks_block_and_name_what_is_left_out(kit):
    got = kit.queue.add([dict(service="youtube", text=dict(title="T", chapters="0:00"), privacy="secret")], "p1", str(kit.film))["posts"][0]
    levels = {c["field"]: c["level"] for c in got["checks"]}
    assert levels == dict(privacy="block", made_for_kids="block", chapters="review")
    with pytest.raises(ValueError):
        kit.queue.approve(got["id"], got["fingerprint"])
    fine = kit.queue.edit(got["id"], dict(privacy="unlisted", options=dict(made_for_kids=False)))
    kit.queue.approve(got["id"], fine["fingerprint"])
    assert kit.queue.send(got["id"])["receipt"]["left_out"] == ["chapters"]


def test_times_in_zones_and_clock_changes():
    pytest.importorskip("zoneinfo")
    try:
        assert m.parse_when("2027-07-01T18:00", "Europe/Berlin") == "2027-07-01T16:00:00Z"
    except ValueError:
        pytest.skip("no time zone data here")
    for at in ("2027-03-28T02:30", "2027-10-31T02:30"):  # skipped, repeated
        with pytest.raises(ValueError, match="clocks change"):
            m.parse_when(at, "Europe/Berlin")
    assert m.parse_when("2027-10-31T02:30+01:00", "Europe/Berlin") == "2027-10-31T01:30:00Z"


def test_missing_numbers_are_not_zero(kit):
    (post,) = ok(kit, tube())
    kit.queue.send(post["id"])
    rows = {r["name"]: r["value"] for r in kit.queue.metrics(post["id"])["metrics"]}
    assert rows == dict(Views=12, Likes=None, Comments=None)


PANEL = r"""
const fs=require('fs'),assert=require('assert'),[ui,rows]=[process.argv[1],JSON.parse(fs.readFileSync(0,'utf8'))];
global.window=global;const calls=[],parts=[];
global.IMK={errorSummary:e=>({message:e.message}),rpc:async(m,p)=>{calls.push([m,p]);return m.endsWith('_list')?{posts:rows.posts}:m.endsWith('_targets')?{targets:rows.targets}:{ok:true}}};
global.IMKExt={part:(slot,html)=>parts.push([slot,html]),vals:fn=>{global.fn=fn}};
for(const f of ['publish-template.js','publish.js'])(0,eval)(fs.readFileSync(ui+'/'+f,'utf8'));
(async()=>{
  const c={state:{tab:'submit',pid:'p1'},setState(p){Object.assign(this.state,p)},toast(){}};
  fn(c,c.state);await new Promise(r=>setTimeout(r,50));const {pb}=fn(c,c.state),html=parts[0][1];
  assert.equal(parts[0][0],'submit');
  const posts=pb.batches.flatMap(b=>b.posts),by=s=>posts[rows.posts.length-1-[...rows.posts].reverse().findIndex(p=>p.state===s)];
  const rowOf={b:pb.batches[0],p:null,c:{color:1,text:1},a:posts.flatMap(p=>p.actions)[0],op:{v:1,label:1}};
  for(const [,path] of html.matchAll(/{{\s*([\w.]+)\s*}}/g)){const [a,k]=path.split('.');
    if(a==='pb')assert(k in pb,path);else if(a==='p')assert(k in posts[0]||k in pb.places[0],path);else assert(k in rowOf[a],path)}
  for(const t of ['div','span','button','sc-if','sc-for','sc-raw-select','section'])assert.equal(html.split('<'+t+' ').length,html.split('</'+t+'>').length,t);
  assert(!/border-left|#[0-9a-f]{3,6}\b/i.test(html));
  const at=rows.posts.findIndex(p=>p.state==='unknown'),labels=posts[at].actions.map(a=>a.label);
  assert(labels.includes('Look again')&&!labels.includes('Try again')&&!labels.includes('Remove'),labels);
  const d=rows.posts.findIndex(p=>p.state==='draft');await posts[d].actions.find(a=>a.label==='Approve').run();
  assert.deepEqual(calls.find(x=>x[0]==='imk_publish_approve')[1],{post_id:rows.posts[d].id,fingerprint:rows.posts[d].fingerprint});
  process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_panel_shows_every_state_and_never_repeats_an_unknown_post(kit):
    kit.server.fault, kit.server.lists = "stuck", False
    batch = kit.queue.add([tube(), dict(tube(), text=dict(title="Draft"))], "p1", str(kit.film))
    first = batch["posts"][0]
    kit.queue.approve(first["id"], first["fingerprint"])
    assert kit.queue.send(first["id"])["state"] == "unknown"
    given = dict(posts=[kit.queue.show(r) for r in kit.queue.rows()], targets=kit.queue.targets())
    done = subprocess.run([shutil.which("node"), "-e", PANEL, str(Path(__file__).resolve().parents[2] / "ui")],
                          input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr


def test_build_gives_typed_actions_and_no_thread_while_idle(kit, monkeypatch):
    mod = types.ModuleType("backend.agent.secrets")
    mod.get_key_fresh, mod.set_key = lambda name: None, lambda *a: None
    monkeypatch.setitem(sys.modules, "backend.agent.secrets", mod)
    core = SimpleNamespace(data=Data(), emit=lambda *a: None)
    acts = publish.build(SimpleNamespace(log=print), core, dict(imk_export_save=lambda job_id: dict(ok=True, path=str(kit.film))))
    assert all(name.startswith("imk_publish_") and fn.__doc__ for name, fn in acts.items())
    got = acts["imk_publish_add"]([dict(service="youtube", account="Me", text=dict(title="T"))], job_id="j1")
    post = got["posts"][0]
    assert got["ok"] and post["route"] == "by_hand"  # no key saved: by hand
    assert acts["imk_publish_approve"](post["id"], "wrong")["code"] == "invalid_arguments"
    acts["imk_publish_approve"](post["id"], post["fingerprint"])
    assert not publish._LIVE[-1].timer
    assert acts["imk_publish_send"](batch=got["batch"], wait=True)["posts"][0]["state"] == "needs_user"
    assert str(kit.film) not in json.dumps(acts["imk_publish_targets"]())
    assert publish.shutdown() == 1
