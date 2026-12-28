"""Generation studio with mock makers: price before anything is made, one payment per shot, lost answers
found again, takes beside the original. Nothing here calls a real provider."""
import base64
import copy
import hashlib
import importlib
from pathlib import Path
import sys
import tempfile
import threading
import time
import types
import unittest

pkg = types.ModuleType("generate_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["generate_checks"] = pkg
contracts = importlib.import_module("generate_checks.contracts")
edit = importlib.import_module("generate_checks.edit")
media = importlib.import_module("generate_checks.media")
media_gen = importlib.import_module("generate_checks.gateway.media_gen")
generate = importlib.import_module("generate_checks.generate")
jobs = importlib.import_module("generate_checks.generate.jobs")
providers = importlib.import_module("generate_checks.generate.providers")

MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 64


class Data:
    def __init__(self):
        self.docs, self.files, self.read_only = {}, {}, False
    def scope(self): return dict(kind="local", readOnly=self.read_only)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in list(self.docs.items()) if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)
    def put_file(self, path, raw): self.files[path] = bytes(raw)
    def get_file(self, path): return self.files.get(path)


class Maker:
    """A provider with job ids. ``lose`` drops the answer of a paid submit, like a timeout does."""

    def __init__(self):
        self.jobs, self.paid, self.asked = {}, 0, []
        self.lose = self.never_arrives = self.down = False
        self.state, self.usd = "done", .4

    def row(self, **more):
        return dict(dict(plugin_id="mock", kind="video", label="Mock Video", fn=None, submit=self.submit, status=self.status, find=self.find,
                         cancel=self.cancel, estimate=lambda prompt, **o: dict(usd=self.usd), terms="Yours to use",
                         capabilities=dict(modes=["text", "image"], durations=[5, 10], aspects=["16:9", "9:16"], seed=True)), **more)

    def submit(self, prompt, client_id="", **options):
        self.asked.append((prompt, options))
        if self.never_arrives:
            raise TimeoutError("timed out")
        self.paid += 1
        self.jobs["ext%d" % self.paid] = client_id
        if self.lose:
            raise TimeoutError("timed out")
        return dict(id="ext%d" % self.paid)

    def find(self, client_id):
        if self.down:
            raise ConnectionError("offline")
        return next((dict(id=k) for k, v in self.jobs.items() if v == client_id), None)

    def status(self, ident):
        if self.down:
            raise ConnectionError("offline")
        if self.state != "done":
            return dict(state=self.state)
        return dict(state="done", b64=base64.b64encode(MP4 + ident.encode()).decode(), mime="video/mp4", cost_usd=.4)

    def cancel(self, ident):
        return dict(charged=False)


class Fixture:
    def __init__(self, test):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        test.addCleanup(folder.cleanup)
        self.data, self.folder = Data(), folder.name
        self.api = types.SimpleNamespace(data=self.data, plugin_id="fixture", local_dir=lambda name="": Path(folder.name) / name,
                                         changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(self.api)
        self.actions = dict(contracts.build(self.api, self.core))
        self.actions.update(edit.build(self.api, self.core))
        self.actions.update(media.build(self.api, self.core))
        self.seconds, self.decodes = 5., True
        self.actions["imk_media_probe"] = self.probe
        self.actions["imk_media_frames"] = lambda **kw: dict(ok=True, frames=[dict(time=0, path="frame.jpg")])
        self.pid = self.actions["imk_project_create"]("Shots")["item"]["id"]
        self.rows = []
        old = media_gen._registry
        media_gen._registry = lambda kind: [r for r in self.rows if r["kind"] == kind]
        test.addCleanup(setattr, media_gen, "_registry", old)
        jobs.build.pace = .01  # never 0: a worker that is left over would keep a processor busy
        self.reopen()

    def reopen(self):
        """What a restart of Ducky leaves: the stored records and nothing in memory."""
        self.tools = generate.build(self.api, self.core, self.actions)

    def __getattr__(self, name):
        return lambda **kw: self.tools["imk_generate_" + name](project_id=self.pid, **kw)

    def rev(self):
        return self.core.get_project(self.pid)["revision"]

    def probe(self, project_id="", media_id="", expected_revision=0, **_):
        def change(doc):
            row = next(m for m in doc["video"]["media"] if m["id"] == media_id)
            row.update(duration=self.seconds, metadata_verified=True, metadata_sha256=row["sha256"])
            return doc
        if not self.decodes:
            return dict(ok=False, code="probe_failed")
        return self.core.mutate(project_id, expected_revision, "probe", change)

    def footage(self, mid, seconds, mime="video/mp4", raw=MP4):
        raw = raw + mid.encode()
        sha = hashlib.sha256(raw).hexdigest()
        aid = self.actions["imk_asset_begin"](self.pid, mid, mime, len(raw), sha)["item"]["id"]
        self.actions["imk_asset_putchunk"](aid, 0, base64.b64encode(raw).decode(), sha)
        assert self.actions["imk_asset_commit"](aid)["ok"]
        put = self.actions["imk_media_put"](self.pid, mid, dict(asset_ref=aid, name=mid, duration=seconds), self.rev())
        assert put["ok"], put
        return mid

    def place(self, mid, at):
        got = self.actions["imk_timeline_apply"](self.pid, action="place_media", payload=dict(media_id=mid, time=at), expected_revision=self.rev())
        assert got["ok"], got
        return got["selection"][0]

    def edit(self, action, **payload):
        got = self.actions["imk_timeline_apply"](self.pid, action=action, payload=payload, expected_revision=self.rev())
        assert got["ok"], got

    def clip(self, ident):
        return next(c for c in self.core.get_project(self.pid)["video"]["clips"] if c["id"] == ident)

    def settle(self, job_id):
        """The job once its worker has nothing left to do."""
        for _ in range(200):
            job = self.status(job_id=job_id)["job"]
            if job["status"] not in ("submitting", "running", "saving"):
                return job
            time.sleep(.01)
        return job

    def later(self, job_id, seconds):
        """The same job, submitted longer ago."""
        key = "generate." + self.pid + "." + job_id
        self.data.docs[key]["submitted_at"] -= seconds


class Shots(unittest.TestCase):
    def setUp(self):
        self.f, self.maker = Fixture(self), Maker()
        self.f.rows.append(self.maker.row())
        self.f.footage("intro", 4)
        self.f.footage("mid", 12)
        self.f.footage("outro", 6)
        self.first = self.f.place("intro", 0)
        self.shot = self.f.place("mid", 4)
        self.f.edit("trim_right", clip_id=self.shot, delta=-7)  # 5 seconds of a 12 second recording
        self.last = self.f.place("outro", 9)

    def quote(self, **kw):
        got = self.f.quote(clip_id=self.shot, **dict(dict(prompt="A duck lands on the roof"), **kw))
        self.assertTrue(got["ok"], got)
        return got

    def made(self, **kw):
        job = self.quote(**kw)["job"]
        got = self.f.make(job_id=job["id"], confirm=True, wait=10)
        self.assertTrue(got["ok"], got)
        return got["job"]

    def test_options_say_what_is_and_is_not_known(self):
        self.f.rows.append(dict(plugin_id="plain", kind="video", fn=lambda p, **o: {}, label="Plain", secret="x"))
        rows = self.f.tools["imk_generate_options"]("video")["items"]
        self.assertEqual([r["id"] for r in rows], ["mock", "plain"])
        self.assertTrue(rows[0]["capabilities"]["finds_lost_jobs"])
        self.assertFalse(rows[1]["capabilities"]["finds_lost_jobs"])
        self.assertIn("seed", rows[1]["capabilities"]["not_stated"])
        self.assertFalse({"fn", "submit", "secret"} & set(rows[1]))

    def test_prices(self):
        for value, amount, unit in ((.25, .25, "USD"), (dict(usd=.4), .4, "USD"), (dict(credits=3), 3, "credits"),
                                    ("~1.5 credits", 1.5, "credits"), ("$0.40", .4, "USD")):
            got = providers.price(value)
            self.assertEqual((got["amount"], got["unit"]), (amount, unit), value)
        for value in ("0.10 USD per second", "$1 - $2", "unknown", None, True, -1, float("nan")):
            self.assertIsNone(providers.price(value)["amount"], value)

    def test_nothing_is_made_without_a_price_and_a_yes(self):
        got = self.quote()
        self.assertEqual((got["job"]["cost"]["text"], got["needs_confirm"]), ("about 0.40 USD", True))
        self.assertEqual(got["job"]["options"]["duration"], 5)  # the shortest length that covers the shot
        refused = self.f.make(job_id=got["job"]["id"])
        self.assertEqual((refused["code"], refused["needs_confirm"]), ("spend_confirmation_required", True))
        self.maker.usd = .9  # the price went up after the yes
        self.assertEqual(self.f.make(job_id=got["job"]["id"], confirm=True)["code"], "over_ceiling")
        self.assertTrue(self.quote(ceiling=.5)["over_ceiling"])
        self.maker.usd = None
        blind = self.quote()
        self.assertFalse(blind["price_known"])
        self.assertEqual(self.f.make(job_id=blind["job"]["id"], confirm=True)["code"], "price_unknown")
        self.assertEqual((self.maker.paid, self.maker.asked), (0, []))

    def test_settings_a_maker_lacks_are_refused_before_paying(self):
        for bad in (dict(duration=7), dict(aspect_ratio="4:3"), dict(reference="nothing"), dict(provider="other"), dict(kind="music")):
            self.assertFalse(self.f.quote(clip_id=self.shot, prompt="x", **bad)["ok"], bad)
        self.f.rows[0] = self.maker.row(capabilities=dict(modes=["text"]))
        self.assertIn("cannot start from a picture", self.f.quote(clip_id=self.shot, prompt="x", reference="first_frame")["error"])
        self.assertEqual(self.quote(seed=7)["job"]["left_out"], ["seed"])

    def test_take_b_is_made_compared_and_swapped_with_its_cost(self):
        job = self.made(reference="first_frame", keep="yellow duck", seed=7)
        self.assertEqual((job["status"], job["take"], job["cost"]["text"]), ("done", "B", "0.40 USD"))
        prompt, options = self.maker.asked[0]
        self.assertIn("Keep the same: yellow duck", prompt)
        self.assertEqual(options, dict(duration=5, seed=7, image="frame.jpg", confirm_spend=True))
        self.assertIn("first frame of the shot", job["sends"][1])
        both = self.f.takes(clip_id=self.shot)
        self.assertEqual([(t["take"], t["in_use"], t["cost"]["text"]) for t in both["items"]], [("A", True, "Original"), ("B", False, "0.40 USD")])
        self.assertEqual((both["before"]["clip_id"], both["after"]["clip_id"], both["spent"]), (self.first, self.last, ["0.40 USD"]))
        self.assertEqual((both["items"][1]["rights"]["provider"], both["items"][1]["rights"]["terms"]), ("Mock Video", "Yours to use"))
        self.assertEqual(len(self.quote()["job"]["sends"][0].split(" and ")), 2)  # remembered for the shot
        self.assertEqual(self.quote(keep=" ")["job"]["sends"], ["your description"])
        self.assertEqual(self.f.takes(clip_id=self.shot)["keep"], "")
        before = self.f.clip(self.shot)
        used = self.f.use(clip_id=self.shot, take="B")
        self.assertTrue(used["ok"], used)
        now = self.f.clip(self.shot)
        self.assertEqual((now["mediaId"], now["start"], now["in"], now["out"], used["short_by"]), (job["media_id"], 4, 0, 5, 0))
        self.assertTrue(self.f.takes(clip_id=self.shot)["items"][1]["in_use"])
        self.assertTrue(self.f.use(clip_id=self.shot, take="original")["ok"])
        self.assertEqual(self.f.clip(self.shot), before)
        self.assertEqual(self.f.clip(self.last)["start"], 9)

    def test_a_short_take_leaves_the_neighbours_and_the_original_length(self):
        self.f.seconds = 3.
        self.made()
        self.assertEqual(self.f.use(clip_id=self.shot, take="B")["short_by"], 2)
        self.assertEqual((self.f.clip(self.shot)["out"], self.f.clip(self.last)["start"]), (3, 9))
        self.f.use(clip_id=self.shot, take="A")
        self.assertEqual(self.f.clip(self.shot)["out"], 5)  # back to the full shot
        self.f.edit("trim_right", clip_id=self.shot, delta=-1)
        self.f.use(clip_id=self.shot, take="B")
        self.f.use(clip_id=self.shot, take="A")
        self.assertEqual(self.f.clip(self.shot)["out"], 4)  # the person's own trim counts

    def test_a_lost_answer_finds_the_paid_job(self):
        self.maker.lose = True
        job = self.made()
        self.assertEqual((job["status"], job["take"], self.maker.paid), ("done", "B", 1))

    def test_a_restart_finds_the_paid_job(self):
        self.maker.lose, self.maker.down = True, True
        quoted = self.quote()["job"]
        old, jobs.build.pace = jobs.build.pace, 30  # this Ducky never gets to ask again
        got = self.f.make(job_id=quoted["id"], confirm=True, wait=.3)["job"]
        jobs.build.pace = old
        self.assertEqual((got["status"], got["may_have_paid"]), ("unknown", True))
        self.maker.down = False
        self.f.reopen()
        job = self.f.settle(quoted["id"])
        self.assertEqual((job["status"], job["cost"]["text"], self.maker.paid), ("done", "0.40 USD", 1))
        self.assertTrue(self.f.make(job_id=quoted["id"], confirm=True)["already"])
        self.assertEqual(self.maker.paid, 1)

    def test_the_same_shot_is_not_paid_for_twice(self):
        calls = []

        def make(prompt, **options):
            calls.append(prompt)
            raise TimeoutError("timed out")
        self.f.rows[0] = dict(plugin_id="plain", kind="video", fn=make, label="Plain", cost="$0.40")
        job = self.made()
        self.assertEqual((job["status"], job["may_have_paid"]), ("unknown", True))
        again = self.quote()["job"]
        refused = self.f.make(job_id=again["id"], confirm=True)
        self.assertEqual((refused["code"], refused["job"]["id"], len(calls)), ("may_pay_twice", job["id"], 1))
        self.f.make(job_id=again["id"], confirm=True, again=True, wait=10)
        self.assertEqual(len(calls), 2)

    def test_a_job_the_maker_never_got_can_be_made_again(self):
        self.maker.never_arrives = True
        quoted = self.quote()["job"]
        old, jobs.build.pace = jobs.build.pace, 30
        self.f.make(job_id=quoted["id"], confirm=True, wait=.3)
        jobs.build.pace = old
        self.f.reopen()
        self.assertEqual(self.f.settle(quoted["id"])["status"], "unknown")  # too early to believe it
        self.f.later(quoted["id"], 120)
        job = self.f.settle(quoted["id"])
        self.assertEqual((job["status"], job["cost"]["text"]), ("failed", "Not charged"))
        self.maker.never_arrives = False
        self.assertEqual(self.made()["status"], "done")

    def test_a_paid_result_survives_a_failed_import(self):
        real = self.f.actions["imk_asset_begin"]
        self.f.actions["imk_asset_begin"] = lambda **kw: dict(ok=False, error="disk full")
        quoted = self.quote()["job"]
        old, jobs.build.pace = jobs.build.pace, 30
        job = self.f.make(job_id=quoted["id"], confirm=True, wait=.3)["job"]
        jobs.build.pace = old
        self.assertEqual(job["status"], "saving")
        self.assertIn("disk full", job["error"])
        self.f.actions["imk_asset_begin"] = real
        self.f.reopen()
        self.assertEqual((self.f.settle(quoted["id"])["status"], self.maker.paid), ("done", 1))
        self.assertEqual(list((Path(self.f.folder) / "generate").iterdir()), [])

    def test_a_worker_from_before_a_reload_does_not_import_the_take_again(self):
        real = self.f.actions["imk_asset_begin"]
        self.f.actions["imk_asset_begin"] = lambda **kw: dict(ok=False, error="disk full")
        quoted, others = self.quote()["job"], threading.enumerate()
        old, jobs.build.pace = jobs.build.pace, 1  # the worker looks again a second from now
        self.f.make(job_id=quoted["id"], confirm=True, wait=.3)
        worker = next(t for t in threading.enumerate() if t.name == "imk-generate" and t not in others)
        self.f.actions["imk_asset_begin"] = real
        self.f.reopen()
        self.assertEqual(self.f.settle(quoted["id"])["status"], "done")
        stored, media = self.f.status(job_id=quoted["id"])["job"], len(self.f.data.files)
        jobs.build.pace = old
        worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual((self.f.status(job_id=quoted["id"])["job"], len(self.f.data.files), self.maker.paid), (stored, media, 1))

    def test_cancel(self):
        quoted = self.quote()["job"]
        self.assertEqual(self.f.cancel(job_id=quoted["id"])["job"]["status"], "cancelled")
        self.maker.state = "running"
        quoted = self.quote()["job"]
        self.f.make(job_id=quoted["id"], confirm=True, wait=.2)
        got = self.f.cancel(job_id=quoted["id"])
        self.assertEqual((got["job"]["status"], got["job"]["cost"]["text"]), ("cancelled", "Not charged"))
        self.maker.state = "done"
        time.sleep(.05)
        self.assertEqual(self.f.status(job_id=quoted["id"])["job"]["status"], "cancelled")

    def test_an_unreadable_take_is_not_used(self):
        self.f.decodes = False
        self.made()
        self.assertFalse(self.f.takes(clip_id=self.shot)["items"][1]["readable"])
        self.assertEqual(self.f.use(clip_id=self.shot, take="B")["code"], "take_not_readable")
        self.assertEqual(self.f.clip(self.shot)["mediaId"], "mid")

    def test_locked_track_note_and_read_only(self):
        job = self.made()
        noted = self.f.note(job_id=job["id"], mark="rejected", note="Lost the logo", rights="Web only until June")
        self.assertEqual((noted["job"]["mark"], noted["job"]["rights"]["note"]), ("rejected", "Web only until June"))
        self.assertEqual(self.f.takes(clip_id=self.shot)["items"][1]["mark"], "rejected")
        self.f.edit("track_toggle", track=self.f.clip(self.shot)["track"], key="lock")
        self.assertIn("locked", self.f.use(clip_id=self.shot, take="B")["error"])
        self.f.data.read_only = True
        self.assertEqual(self.f.quote(clip_id=self.shot, prompt="x")["code"], "read_only")

    def test_shot_in_another_video_and_a_removed_original(self):
        self.made()
        self.assertTrue(self.f.use(clip_id=self.shot, take="B")["ok"])
        removed = self.f.actions["imk_media_remove"](self.f.pid, "mid", self.f.rev())
        self.assertTrue(removed["ok"], removed)
        other = next(q["id"] for q in self.f.core.get_project(self.f.pid)["video"]["seqs"] if q["vMode"] == "gameplay")
        self.assertTrue(self.f.actions["imk_sequence_apply"](self.f.pid, "switch", dict(sequence_id=other), self.f.rev())["ok"])
        self.f.seconds = 12.
        back = self.f.use(clip_id=self.shot, take="A")
        self.assertTrue(back["ok"], back)
        video = self.f.core.get_project(self.f.pid)["video"]
        clip = next(c for q in video["seqs"] for c in q["clips"] if c["id"] == self.shot)
        self.assertEqual((clip["mediaId"], clip["out"], video["clips"]), ("mid", 5, []))


SCRIPT = """Scene 1: The drop
[The bus over the island] Welcome to Duck Island!

Four teams race for the golden egg. [Wide shot of the bridge]

# The twist
The bridge falls after every round, so the way back is never the same.

[Logo] Play it today."""


class Storyboards(unittest.TestCase):
    def setUp(self):
        self.f, self.maker = Fixture(self), Maker()
        self.f.rows.append(self.maker.row())

    def call(self, tool, /, **kw):
        return self.f.tools["imk_storyboard_" + tool](project_id=self.f.pid, **kw)

    def ok(self, tool, /, **kw):
        got = self.call(tool, **kw)
        self.assertTrue(got["ok"], got)
        return got

    def export(self, sequence_id):
        exports = importlib.import_module("generate_checks.gateway.exports")
        done = []

        def create(project_id="", sequence_id="", kind="webm", expected_revision=None):
            done.append(sequence_id)
            return dict(ok=True)
        wrapped = exports.wrap_export_actions(dict(self.f.actions, imk_render_create=create))
        got = wrapped["imk_render_create"](project_id=self.f.pid, sequence_id=sequence_id)
        self.assertEqual(got["ok"], bool(done))
        return got

    def test_a_script_becomes_an_editable_video_with_placeholders(self):
        self.f.footage("bridge", 20)
        story = self.ok("make", text=SCRIPT, name="Duck Island", aspect="9:16")["item"]
        self.assertEqual([c["purpose"] for c in story["cards"]], ["The drop", "Scene 2", "The twist", "Ending"])
        self.assertEqual((story["cards"][0]["say"], story["cards"][0]["show"]), ("Welcome to Duck Island!", "The bus over the island"))
        self.assertEqual(story["text"], "4 cards, 4 missing")
        self.assertEqual(story["cards"][1]["suggested"][0]["media_id"], "bridge")
        self.ok("edit", story_id=story["id"], card_id=story["cards"][1]["id"], fields=dict(source=dict(media_id="bridge", start=3)))
        built = self.ok("build", story_id=story["id"])
        self.assertEqual((built["item"]["missing"], built["item"]["cards"][1]["state"]), (3, "ready"))
        video = self.f.core.get_project(self.f.pid)["video"]
        self.assertEqual((video["seqCur"], video["aspect"], len(video["clips"])), (built["sequence_id"], "9:16", 4))
        self.assertEqual(next(q["name"] for q in video["seqs"] if q["id"] == built["sequence_id"]), "Duck Island")
        self.assertEqual(video["clips"][1]["in"], 3)
        self.assertAlmostEqual(video["clips"][3]["start"], sum(c["seconds"] for c in built["item"]["cards"][:3]), 2)
        self.assertTrue(self.ok("build", story_id=story["id"])["already"])

        refused = self.export(built["sequence_id"])
        self.assertEqual((refused["code"], len(refused["missing"])), ("placeholders", 3))
        self.assertIn("The drop The bus over the island", refused["error"])
        self.assertFalse(self.call("draft", sequence_id=built["sequence_id"])["ok"])
        self.ok("draft", sequence_id=built["sequence_id"], confirm=True)
        self.assertTrue(self.export(built["sequence_id"])["ok"])
        self.assertFalse(self.export(built["sequence_id"])["ok"])  # one draft only
        other = next(q["id"] for q in video["seqs"] if q["id"] != built["sequence_id"])
        self.assertTrue(self.export(other)["ok"])

        # One placeholder gets the person's own shot, the others a made one.
        cards = built["item"]["cards"]
        self.ok("edit", story_id=story["id"], sheet=dict(colors="yellow and teal"))
        self.ok("edit", story_id=story["id"], card_id=cards[0]["id"], fields=dict(source=dict(media_id="bridge")))
        self.assertNotIn("text", self.f.clip(cards[0]["clip_id"]))
        for one in (cards[2], cards[3]):
            quoted = self.f.quote(clip_id=one["clip_id"], prompt=one["show"] or one["say"])
            self.assertTrue(quoted["ok"], quoted)
            job = self.f.make(job_id=quoted["job"]["id"], confirm=True, wait=10)["job"]
            self.assertEqual((job["status"], job["take"]), ("done", "B"))
            self.assertEqual(self.f.takes(clip_id=one["clip_id"])["items"][0]["name"], "Placeholder")
            self.assertTrue(self.f.use(clip_id=one["clip_id"], take="B")["ok"])
        self.assertIn("colors: yellow and teal", self.maker.asked[0][0])
        done = self.ok("get", story_id=story["id"])["item"]
        self.assertEqual([c["state"] for c in done["cards"]], ["ready", "ready", "made", "made"])
        self.assertEqual((done["cards"][2]["cost"], done["cards"][2]["rights"]["provider"], done["missing"]), ("0.40 USD", "Mock Video", 0))
        self.assertTrue(self.export(built["sequence_id"])["ok"])
        self.assertTrue(self.f.use(clip_id=cards[2]["clip_id"], take="A")["ok"])  # back to the placeholder
        self.assertTrue(self.f.clip(cards[2]["clip_id"])["text"].startswith("Missing shot"))
        self.assertFalse(self.export(built["sequence_id"])["ok"])

    def test_long_text_is_parted_between_sentences(self):
        words = "This sentence has exactly eight words in it. " * 6
        cards = self.ok("make", text=words)["item"]["cards"]
        self.assertEqual(" ".join(c["say"] for c in cards), words.strip())
        self.assertTrue(all(2 <= c["seconds"] <= 8 for c in cards), cards)
        self.assertGreater(len(self.ok("make", text="\u6700\u521d\u306e\u6587\u3067\u3059\u3088\u306d\u3047\u3002" * 4)["item"]["cards"]), 1)

    def test_a_brief_keeps_its_claims_and_says_what_it_lacks(self):
        story = self.ok("make", source="brief", seconds=16, text="Title: Egg Rush\nGoal: more players\n- Four teams\n- 12 maps\nCTA: Play now")["item"]
        self.assertEqual([c["show"] for c in story["cards"]], ["Egg Rush", "Four teams", "12 maps", "Play now"])
        self.assertEqual((story["seconds"], story["brief_lacks"], story["name"]), (16, ["audience"], "Egg Rush"))
        self.assertFalse(self.call("make", source="brief", brief=dict(tone="fast"))["ok"])

    def test_a_recording_gives_its_best_scenes_in_order(self):
        self.f.footage("match", 60)
        plain = self.ok("make", source="recording", media_id="match", seconds=12)["item"]
        self.assertEqual((plain["count"], plain["seconds"], plain["missing"]), (3, 12, 0))
        scenes = [dict(id=i, start=i * 10., end=i * 10. + 8, tag="t%d" % i, score=s, flag=f)
                  for i, (s, f) in enumerate([(10, None), (90, None), (99, "blurry"), (80, None), (20, None)])]
        self.f.data.docs["media." + self.f.pid + ".match"]["scenes"] = scenes
        best = self.ok("make", source="recording", media_id="match", seconds=12)["item"]
        self.assertEqual([c["show"] for c in best["cards"]], ["t1", "t3"])
        self.assertEqual(best["cards"][0]["source"], dict(media_id="match", start=11))
        self.assertTrue(self.export(self.ok("build", story_id=best["id"])["sequence_id"])["ok"])

    def test_local_only_never_quotes_a_paid_maker(self):
        self.f.rows.append(dict(plugin_id="home", kind="video", label="Home", paid=False,
                                fn=lambda p, **o: dict(b64=base64.b64encode(MP4).decode(), mime="video/mp4")))
        story = self.ok("make", source="scenes", scenes=[dict(show="A duck", seconds=4)], allow_paid=False)["item"]
        clip = self.ok("build", story_id=story["id"])["item"]["cards"][0]["clip_id"]
        self.assertEqual(self.f.quote(clip_id=clip, prompt="A duck", provider="mock")["code"], "local_only")
        free = self.f.quote(clip_id=clip, prompt="A duck", provider="home")
        self.assertEqual((free["needs_confirm"], free["job"]["cost"]["text"]), (False, "Free"))
        self.assertEqual(self.f.make(job_id=free["job"]["id"], wait=10)["job"]["status"], "done")
        self.assertEqual(self.maker.asked, [])

    def test_cards_are_added_ordered_and_removed(self):
        story = self.ok("make", source="scenes", scenes=[dict(show="one"), dict(show="two")])["item"]
        one, two = (c["id"] for c in story["cards"])
        added = self.ok("edit", story_id=story["id"], card_id=one, add=dict(show="between"))["item"]
        self.assertEqual([c["show"] for c in added["cards"]], ["one", "between", "two"])
        ids = [c["id"] for c in added["cards"]][::-1]
        self.assertEqual([c["show"] for c in self.ok("edit", story_id=story["id"], order=ids)["item"]["cards"]], ["two", "between", "one"])
        self.assertEqual(self.ok("edit", story_id=story["id"], card_id=two, remove=True)["item"]["count"], 2)
        for bad in (dict(order=[one]), dict(card_id="nope", fields={}), dict(card_id=one, fields=dict(source=dict(media_id="gone"))), dict(sheet=dict(mood="x"))):
            self.assertFalse(self.call("edit", story_id=story["id"], **bad)["ok"], bad)
        self.assertEqual(self.ok("get")["items"][0]["count"], 2)


if __name__ == "__main__":
    unittest.main()
