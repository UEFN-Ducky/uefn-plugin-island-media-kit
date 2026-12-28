"""The precise edits: lengths stay right, footage limits hold, locked tracks refuse, everything undoes."""
import copy
import itertools
import unittest
from unittest import mock

from backend import contracts, edit, media, render
from backend.contracts.acceptance import Fixture
from backend.edit import anim, fields, ops, timeline as tl
from backend.edit.ops import common
from backend.render import hooks


def clip(ident, track, start, a, b, **more):
    return dict(edit.tl.deepcopy(tl.CLIP0), id=ident, mediaId=more.pop("media", "v"), track=track, start=start, **{"in": a, "out": b, **more})


def state(**lanes):
    """V1: a 0-4, b 4-8, c 8-12 (source 10-14 of 30 s each); music on A1 over all of it, a title on T1."""
    return dict(
        clips=[clip("a", "V1", 0, 10, 14), clip("b", "V1", 4, 10, 14), clip("c", "V1", 8, 10, 14),
               clip("music", "A1", 0, 0, 5, media="m"), clip("late", "A1", 9, 5, 7, media="m"),
               dict(clip("title", "T1", 9, 0, 2, media=None), kind="text", text="Hi")],
        lanes=[dict(id="T1", **lanes.get("T1", {})), dict(id="V1", main=True, **lanes.get("V1", {})), dict(id="A1", **lanes.get("A1", {}))],
        media=[dict(id="v", kind="video", duration=30), dict(id="w", kind="video", duration=6), dict(id="m", kind="audio", duration=60),
               dict(id="p", kind="image")],
        markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, aspect="16:9")


def spans(s, track="V1"):
    return [(c["id"], round(c["start"], 4), round(tl.end(c), 4)) for c in sorted(s["clips"], key=lambda c: c["start"]) if c["track"] == track]


def of(s, ident):
    return next(c for c in s["clips"] if c["id"] == ident)


class Ops(unittest.TestCase):
    def setUp(self):
        self.count = itertools.count()
        self.s = state()

    def do(self, action, s=None, ctx=None, **payload):
        before = copy.deepcopy(s or self.s)
        result = tl.reduce(s or self.s, action, payload, ctx, lambda: "n%d" % next(self.count))
        self.assertEqual(s or self.s, before, "the input is never changed")
        self.info = result["uiEffects"]
        return result["state"]


class TrimTests(Ops):
    def test_roll_keeps_the_length(self):
        for frames in (10, -10):
            s = self.do("roll", clip_id="a", frames=frames, fps=30)
            by = frames / 30
            self.assertEqual(spans(s), [("a", 0, round(4 + by, 4)), ("b", round(4 + by, 4), 8), ("c", 8, 12)])
            self.assertAlmostEqual(of(s, "b")["in"], 10 + by)
            self.assertEqual(self.info["length_after"], self.info["length_before"])
        self.assertEqual(self.info["ranges"], [[0, 8]])

    def test_roll_stops_at_the_footage_and_needs_a_cut(self):
        s = self.do("roll", clip_id="a", delta=-50)
        self.assertTrue(self.info["limited"])
        self.assertAlmostEqual(tl.length(of(s, "a")), 1 / 30)
        s = self.do("roll", clip_id="a", frames=9999)
        self.assertAlmostEqual(self.info["applied"] * 30, round(self.info["applied"] * 30))
        with self.assertRaisesRegex(ValueError, "No clip starts"):
            self.do("roll", clip_id="c", delta=1)

    def test_ripple_moves_what_follows(self):
        s = self.do("ripple", clip_id="a", edge="out", delta=-1)
        self.assertEqual(spans(s), [("a", 0, 3), ("b", 3, 7), ("c", 7, 11)])
        self.assertEqual(spans(s, "A1"), spans(self.s, "A1"))
        s = self.do("ripple", clip_id="b", edge="in", delta=1.5)
        self.assertEqual(spans(s), [("a", 0, 4), ("b", 4, 6.5), ("c", 6.5, 10.5)])
        self.assertEqual(of(s, "b")["in"], 11.5)
        s = self.do("ripple", clip_id="b", edge="out", delta=99)
        self.assertEqual(of(s, "b")["out"], 30)
        self.assertEqual(self.info["applied"], 16)

    def test_ripple_takes_synced_tracks_along_but_not_locked_ones(self):
        s = self.do("ripple", state(A1=dict(sync=True), T1=dict(sync=True, lock=True)), clip_id="a", delta=-1)
        self.assertEqual(spans(s, "A1"), [("music", 0, 5), ("late", 8, 10)])
        self.assertEqual(spans(s, "T1"), [("title", 9, 11)])

    def test_ripple_to_the_playhead(self):
        s = self.do("ripple_to", ctx=dict(tNow=5), clip_id="b", edge="in")
        self.assertEqual((spans(s)[1:], of(s, "b")["in"]), ([("b", 4, 7), ("c", 7, 11)], 11))
        s = self.do("ripple_to", clip_id="b", edge="out", at=5)
        self.assertEqual((spans(s)[1:], of(s, "b")["out"]), ([("b", 4, 5), ("c", 5, 9)], 11))

    def test_slip_changes_only_the_footage(self):
        self.s["clips"][1].update(speed=2, out=18)
        s = self.do("slip", clip_id="b", delta=3)
        self.assertEqual((of(s, "b")["in"], of(s, "b")["out"]), (16, 24))
        self.assertEqual(spans(s), spans(self.s))
        s = self.do("slip", clip_id="b", delta=-99)
        self.assertEqual((of(s, "b")["in"], of(s, "b")["out"], self.info["applied"]), (0, 8, -5))
        with self.assertRaises(ValueError):
            self.do("slip", clip_id="title", delta=1)

    def test_slide_moves_between_its_neighbours(self):
        s = self.do("slide", clip_id="b", delta=1)
        self.assertEqual(spans(s), [("a", 0, 5), ("b", 5, 9), ("c", 9, 12)])
        self.assertEqual((of(s, "b")["in"], of(s, "c")["in"]), (10, 11))
        self.assertEqual(self.info["length_after"], 12)
        s = self.do("slide", clip_id="late", delta=-9)
        self.assertEqual(spans(s, "A1"), [("music", 0, 5), ("late", 5, 7)])

    def test_a_picture_only_changes_its_length(self):
        self.s["clips"][1] = clip("b", "V1", 4, 0, 4, media="p")
        s = self.do("roll", clip_id="a", delta=-2)
        self.assertEqual((of(s, "b")["in"], of(s, "b")["out"], spans(s)[1]), (0, 6, ("b", 2, 8)))

    def test_a_clip_with_its_own_clock_moves_but_keeps_its_edges(self):
        held = lambda c: bool(c.get("demo_hold"))
        keep = list(hooks._clocks)
        hooks.timing(held, length=lambda c: c["demo_hold"], source=lambda c, p: c["in"])
        try:
            self.s["clips"][1]["demo_hold"] = 4
            with self.assertRaisesRegex(ValueError, "own timing"):
                self.do("ripple", clip_id="b", delta=1)
            s = self.do("ripple", clip_id="a", delta=-1)
            self.assertEqual(spans(s)[1:], [("b", 3, 7), ("c", 7, 11)])
        finally:
            hooks._clocks[:] = keep


class AssembleTests(Ops):
    def test_insert_cuts_and_moves(self):
        s = self.do("insert", media_id="w", at=5, **{"in": 1, "out": 3})
        self.assertEqual(spans(s), [("a", 0, 4), ("b", 4, 5), ("n0", 5, 7), ("n1", 7, 10), ("c", 10, 14)])
        self.assertEqual((of(s, "b")["out"], of(s, "n1")["in"]), (11, 11))
        self.assertEqual(self.info["length_after"] - self.info["length_before"], 2)
        self.assertEqual(self.info["ranges"], [[4, 14]])

    def test_overwrite_moves_nothing(self):
        s = self.do("overwrite", media_id="w", at=5, **{"in": 0, "out": 2})
        self.assertEqual(spans(s), [("a", 0, 4), ("b", 4, 5), ("n0", 5, 7), ("n1", 7, 8), ("c", 8, 12)])
        self.assertEqual(of(s, "n1")["in"], 13)
        s = self.do("overwrite", media_id="w", at=3, **{"in": 0, "out": 6})
        self.assertEqual([r[1:] for r in spans(s)], [(0, 3), (3, 9), (9, 12)])
        self.assertEqual((of(s, "c")["in"], self.info["length_after"]), (11, 12))

    def test_three_points_give_the_fourth(self):
        made = lambda s: next(c for c in s["clips"] if c["id"].startswith("n"))
        for given, want in ((dict(at=20, until=22, **{"in": 3}), (20, 3, 5)), (dict(at=20, until=22, out=5), (20, 3, 5)),
                            (dict(until=22, out=5, **{"in": 3}), (20, 3, 5)), (dict(at=20, out=5, **{"in": 3}), (20, 3, 5))):
            c = made(self.do("overwrite", media_id="w", **given))
            self.assertEqual((c["start"], c["in"], c["out"]), want)
        with self.assertRaisesRegex(ValueError, "use fit"):
            self.do("insert", media_id="w", at=20, until=21, out=5, **{"in": 3})
        with self.assertRaisesRegex(ValueError, "not in the footage"):
            self.do("insert", media_id="w", at=0, **{"in": 3, "out": 7})

    def test_append_and_sound_track(self):
        self.assertEqual(spans(self.do("append", media_id="w"))[-1], ("n0", 12, 18))
        self.assertEqual(spans(self.do("append", media_id="m", out=3), "A1")[-1][1:], (11, 14))

    def test_replace_keeps_look_and_length(self):
        self.s["clips"][1].update(anim=[dict(t=0, x=5), dict(t=2, x=0)], exp=1.2, volume=.4)
        s = self.do("replace", clip_id="b", media_id="w", **{"in": 1})
        want = dict(of(self.s, "b"), mediaId="w", **{"in": 1, "out": 5})
        self.assertEqual(of(s, "b"), want)
        with self.assertRaisesRegex(ValueError, "1.00 s too short"):
            self.do("replace", clip_id="b", media_id="w", **{"in": 3})
        with self.assertRaises(ValueError):
            self.do("replace", clip_id="b", media_id="m")

    def test_fit_to_fill(self):
        s = self.do("fit", clip_id="b", media_id="w")
        self.assertEqual((of(s, "b")["speed"], spans(s)), (1.5, spans(self.s)))
        s = self.do("fit", clip_id="b", length=2)
        self.assertEqual((of(s, "b")["speed"], spans(s)[1:]), (2, [("b", 4, 6), ("c", 6, 10)]))
        with self.assertRaisesRegex(ValueError, "speed of"):
            self.do("fit", clip_id="b", length=.01)

    def test_lift_leaves_the_gap_extract_closes_it(self):
        self.assertEqual(spans(self.do("lift", clip_ids=["b"])), [("a", 0, 4), ("c", 8, 12)])
        self.assertEqual(spans(self.do("extract", clip_ids=["b"])), [("a", 0, 4), ("c", 4, 8)])
        s = self.do("lift", start=3, stop=9, tracks=["V1"])
        self.assertEqual(spans(s), [("a", 0, 3), ("c", 9, 12)])
        s = self.do("extract", start=3, stop=5)
        self.assertEqual(spans(s), [("a", 0, 3), ("b", 3, 6), ("c", 6, 10)])
        self.assertEqual(spans(s, "A1"), [("music", 0, 3), ("late", 7, 9)])
        self.assertEqual(self.info["length_after"], 10)

    def test_extract_moves_a_synced_track_once(self):
        s = self.do("extract", state(T1=dict(sync=True)), clip_ids=["b", "music"])
        self.assertEqual(spans(s, "T1"), [("title", 1, 3)])
        self.assertEqual(spans(s, "A1"), [("late", 4, 6)])
        # The plain delete with ripple does the same.
        s = self.do("delete", state(T1=dict(sync=True)), clip_ids=["b"], ripple=True)
        self.assertEqual((spans(s, "T1"), spans(s)), ([("title", 5, 7)], [("a", 0, 4), ("c", 4, 8)]))

    def test_paste_attributes(self):
        self.s["clips"][0].update(exp=1.4, volume=.2, anim=[dict(t=0, x=3)], speed=1, trans="wipe")
        self.s["clips"][1].update(link="x")
        s = self.do("paste_attributes", from_id="a", clip_ids=["b", "late"])
        b = of(s, "b")
        self.assertEqual((b["exp"], b["volume"], b["anim"], b["trans"], b["link"], b["in"]), (1.4, .2, [dict(t=0, x=3)], "wipe", "x", 10))
        self.assertEqual((of(s, "late")["volume"], of(s, "late")["exp"]), (.2, 1))
        s = self.do("paste_attributes", from_id="a", clip_ids=["b"], fields=["exp"])
        self.assertEqual((of(s, "b")["exp"], of(s, "b")["volume"]), (1.4, 1))
        with self.assertRaisesRegex(ValueError, "speed"):
            self.do("paste_attributes", from_id="a", clip_ids=["b"], fields=["speed"])

    def test_freeze_holds_the_frame(self):
        keep, table = list(hooks._clocks), dict(fields.TABLES["clip"])
        if "hold" not in table:
            fields.TABLES["clip"]["hold"] = ("test", fields.Field(0, 0, 600))
        hooks.timing(lambda c: bool(c.get("hold")), length=lambda c: c["hold"], source=lambda c, p: c["in"])
        try:
            self.s["clips"][1]["anim"] = [dict(t=0, x=0), dict(t=4, x=40)]
            s = self.do("freeze", clip_id="b", at=5, length=2)
            self.assertEqual([r[1:] for r in spans(s)], [(0, 4), (4, 5), (5, 7), (7, 10), (10, 14)])
            still = next(c for c in s["clips"] if c.get("hold"))
            self.assertEqual((still["in"], still["muted"], still["anim"]), (11, True, [dict(t=0, x=10)]))
        finally:
            hooks._clocks[:] = keep
            fields.TABLES["clip"].clear()
            fields.TABLES["clip"].update(table)


class CurveTests(Ops):
    def test_a_cut_keeps_the_curve_on_both_sides(self):
        keys = [dict(t=.5, x=0, scale=1), dict(t=2, x=40, ease="inOut"), dict(t=3, scale=2, ease="back"), dict(t=3.5, x=-10)]
        self.s["clips"][0]["anim"] = keys
        for at in (.2, 1.1, 2, 2.7, 3.8):
            s = self.do("split", clip_ids=["a"], time=at)
            left, right = of(s, "a"), next(c for c in s["clips"] if c["start"] == at)
            for i in range(40):
                t = i * .1
                side, local = (left, t) if t < at else (right, t - at)
                for prop, close in (("x", .4), ("scale", .02)):
                    self.assertAlmostEqual(anim.value(side["anim"], prop, local), anim.value(keys, prop, t), delta=close, msg=(at, t, prop))
            self.assertEqual(right["anim"], anim.normalize(right["anim"]))
            self.assertAlmostEqual(anim.value(right["anim"], "x", 0), anim.value(keys, "x", at), places=3)

    def test_effects_keep_their_moment(self):
        c = dict(clip("a", "V1", 0, 0, 4), fx=[dict(id="1", start=1, end=3), dict(id="2", start=0, end=1), dict(id="3")])
        self.assertEqual(common.cut(c, 2, tl.uid)[1]["fx"], [dict(id="1", start=0, end=1), dict(id="3")])


class SafetyTests(Ops):
    CALLS = dict(ripple=dict(clip_id="b", delta=1), ripple_to=dict(clip_id="b", at=5), roll=dict(clip_id="a", delta=1), slip=dict(clip_id="b", delta=1),
                 slide=dict(clip_id="b", delta=1), insert=dict(media_id="w", at=5), overwrite=dict(media_id="w", at=5), append=dict(media_id="w"),
                 replace=dict(clip_id="b", media_id="w"), fit=dict(clip_id="b", media_id="w"), lift=dict(clip_ids=["b"]), extract=dict(clip_ids=["b"]),
                 paste_attributes=dict(from_id="a", clip_ids=["b"]), freeze=dict(clip_id="b", at=5))

    def test_a_locked_track_refuses_every_edit(self):
        for action in set(ops.OPS) & set(self.CALLS):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "locked"):
                self.do(action, state(V1=dict(lock=True)), **self.CALLS[action])

    def test_a_missing_value_says_what_the_edit_takes(self):
        with self.assertRaisesRegex(ValueError, "Give clip_id"):
            self.do("roll", delta=1)
        for action, doc in ops.catalog().items():
            self.assertTrue(doc, action)

    def test_track_switches_and_named_tracks(self):
        s = self.do("track_toggle", track="A1", key="sync")
        self.assertTrue(tl.lane(s, "A1")["sync"])
        self.assertNotIn("sync", tl.lane(self.do("track_toggle", s, track="A1", key="sync"), "A1"))
        s = self.do("delete", state(T1=dict(name="Titles")), clip_ids=["title"])
        self.assertTrue(tl.lane(s, "T1"))


class CallTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture((contracts, edit, media, render))
        patched = mock.patch.object(edit, "ACTIONS", tuple(edit.ACTIONS) + tuple(ops.OPS))
        patched.start()
        self.addCleanup(patched.stop)
        self.call = ops.build(self.f.api, self.f.core, self.f.actions)["imk_edit_ops"]
        s = state()
        self.pid = self.f.call("imk_project_create", name="Ops")["item"]["id"]
        doc = self.f.core.get_project(self.pid)
        self.sid = doc["video"]["seqCur"]
        seq = next(q for q in doc["video"]["seqs"] if q["id"] == self.sid)
        for k in ("clips", "lanes"):
            seq[k] = doc["video"][k] = s[k]
        doc["video"]["media"] = [dict(m, name=m["id"]) for m in s["media"]]
        saved = self.f.core.save_project(self.pid, dict(video=doc["video"]), doc["revision"], "test")
        self.assertTrue(saved["ok"], saved)

    def now(self):
        doc = self.f.core.get_project(self.pid)
        return doc["revision"], doc["video"]["clips"]

    def test_saves_once_and_undoes(self):
        revision, clips = self.now()
        tried = self.call(self.pid, self.sid, "roll", dict(clip_id="a", frames=10), expected_revision=revision, dry_run=True)
        self.assertTrue(tried["ok"], tried)
        self.assertEqual(self.now(), (revision, clips))
        done = self.call(self.pid, self.sid, "roll", dict(clip_id="a", frames=10), expected_revision=revision)
        self.assertTrue(done["ok"], done)
        self.assertEqual((done["ranges"], done["length_after"], self.now()[0]), (tried["ranges"], 12, revision + 1))
        self.assertNotEqual(self.now()[1], clips)
        undone = self.f.call("imk_timeline_undo", project_id=self.pid, sequence_id=self.sid, expected_revision=revision + 1)
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(self.now()[1], clips)

    def test_refusals(self):
        revision, _ = self.now()
        self.assertEqual(self.call(self.pid, self.sid, "roll", dict(clip_id="a", delta=1), expected_revision=revision - 1)["code"], "revision_conflict")
        self.assertEqual(self.call(self.pid, self.sid, "roll", dict(clip_id="a", delta=1), expected_revision=revision - 1, dry_run=True)["code"], "revision_conflict")
        self.assertIn("Available", self.call(self.pid, self.sid, "wobble")["error"])
        self.assertIn("roll", self.call()["actions"])


if __name__ == "__main__":
    unittest.main()
