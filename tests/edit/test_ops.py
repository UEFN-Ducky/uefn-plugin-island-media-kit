"""The precise edits: lengths stay right, footage limits hold, locked tracks refuse, everything undoes."""
import copy
import glob
import itertools
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend import contracts, edit, effects, media, render, retime  # noqa: F401  (effects registers clip.fx, retime clip.hold)
from backend.contracts.acceptance import Fixture
from backend.edit import anim, fields, ops, timeline as tl
from backend.edit.ops import align, common
from backend.render import hooks
from backend.render.graph import compile_graph
from backend.render.spec import make_request

FFMPEG = next(iter(sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "UEFN-Ducky", "tools", "ffmpeg", "*", "ffmpeg.exe")))), "")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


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

    def test_a_file_whose_length_is_not_known_yet(self):
        for status, said in (("queued", "Take 1.mp4 is still being read"), ("processing", "still being read"), ("failed", "could not be read. Read it again")):
            self.s["media"].append(dict(id="late", kind="video", name="Take 1.mp4", duration=None, ingest_status=status))
            for action, payload in (("place_media", dict(t=0, track="V1")), ("place_media", dict(append=True)), ("insert", dict(at=5)), ("overwrite", dict(at=5)), ("append", {})):
                with self.subTest(status=status, action=action), self.assertRaisesRegex(ValueError, said):
                    self.do(action, media_id="late", **payload)
            self.s["media"].pop()
        self.assertEqual(tl.length(next(c for c in self.do("place_media", media_id="p", append=True)["clips"] if c["id"] == "n0")), 5, "a picture has no length of its own")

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
        self.s["clips"][1]["anim"] = [dict(t=0, x=0), dict(t=4, x=40)]
        s = self.do("freeze", clip_id="b", at=5, length=2)
        self.assertEqual([r[1:] for r in spans(s)], [(0, 4), (4, 5), (5, 7), (7, 10), (10, 14)])
        still = next(c for c in s["clips"] if c.get("hold"))
        self.assertEqual((still["in"], still["muted"], still["anim"]), (11, True, [dict(t=0, x=10)]))
        self.assertAlmostEqual(tl.length(still), 2, 9)
        self.assertEqual({hooks.source_at(still, n / 30) for n in range(60)}, {11}, "one picture the whole time")

    def test_a_freeze_as_short_as_a_frame_and_of_a_fast_clip(self):
        s = self.do("freeze", clip_id="b", at=5, length=.03)
        self.assertEqual(spans(s)[2][1], 5)
        self.assertFalse([c for c in s["clips"] if c.get("hold")], "one frame needs no freeze")
        self.s["clips"][2].update(speed=2)
        s = self.do("freeze", clip_id="c", at=9, length=1.5)
        still = next(c for c in s["clips"] if c.get("hold"))
        self.assertAlmostEqual(tl.length(still), 1.5, 9)
        self.assertEqual({hooks.source_at(still, n / 30) for n in range(45)}, {12})


class LinkTests(Ops):
    def setUp(self):
        super().setUp()
        self.s["clips"] = self.s["clips"][:3]
        self.s = self.do("detach_sound", clip_id="b")
        self.sound = self.info["sound"]

    def places(self, s):
        return [(round(c["start"], 4), round(tl.end(c), 4), round(c["in"], 4)) for c in (of(s, "b"), of(s, self.sound))]

    def test_detached_sound_is_a_partner(self):
        b, sound = of(self.s, "b"), of(self.s, self.sound)
        self.assertTrue(b["muted"] and not sound["muted"] and b["link"] == sound["link"])
        self.assertEqual((sound["kind"], sound["track"], self.places(self.s)), ("audio", "A1", [(4, 8, 10), (4, 8, 10)]))
        with self.assertRaisesRegex(ValueError, "is off"):
            self.do("detach_sound", clip_id="b")

    def test_every_edit_keeps_picture_and_sound_together(self):
        for action, args in (("ripple", dict(clip_id="b", edge="in", delta=1)), ("ripple", dict(clip_id="b", edge="out", delta=-1)), ("roll", dict(clip_id="b", delta=1)),
                             ("slip", dict(clip_id="b", delta=2)), ("slide", dict(clip_id="b", delta=1)), ("fit", dict(clip_id="b", length=2)),
                             ("insert", dict(media_id="w", at=2)), ("extract", dict(clip_ids=["a"])), ("ripple", dict(clip_id="a", delta=-1))):
            with self.subTest(action=action, args=args):
                s = self.do(action, **args)
                self.assertNotEqual(self.places(s), self.places(self.s))
                self.assertEqual(*self.places(s))
        s = self.do("move", ctx=dict(snap=False), clip_ids=["b"], delta=20)
        self.assertEqual(self.places(s), [(24, 28, 10)] * 2)
        self.assertEqual(len(self.do("delete", clip_ids=["b"])["clips"]), 2)

    def test_a_cut_makes_two_pairs(self):
        for s in (self.do("split", clip_ids=["b"], time=5), self.do("insert", media_id="w", at=5)):
            links = {}
            for c in s["clips"]:
                if c.get("link"):
                    links.setdefault(c["link"], []).append((round(c["start"], 4), round(tl.end(c), 4)))
            self.assertEqual(len(links), 2)
            for pair in links.values():
                self.assertEqual(len(pair), 2)
                self.assertEqual(pair[0], pair[1])

    def test_alone_gives_a_j_cut_and_resync_undoes_a_slip(self):
        s = self.do("ripple", clip_id=self.sound, edge="out", delta=1, alone=True)
        self.assertEqual([p[:2] for p in self.places(s)], [(4, 8), (4, 9)])
        s = self.do("move", ctx=dict(snap=False), clip_ids=[self.sound], delta=.3, alone=True)
        self.assertEqual(*self.places(self.do("resync", s, clip_id="b")))
        self.assertAlmostEqual(self.info["moved"], .3)

    def test_a_locked_sound_track_refuses(self):
        tl.lane(self.s, "A1")["lock"] = True
        for action, args in (("ripple", dict(clip_id="b", delta=-1)), ("ripple", dict(clip_id="a", delta=-1)), ("extract", dict(clip_ids=["b"])), ("insert", dict(media_id="w", at=5))):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "locked"):
                self.do(action, **args)

    def test_unlink_group_and_copy(self):
        s = self.do("unlink", clip_ids=["b"])
        self.assertFalse(any("link" in c for c in s["clips"]))
        s = self.do("group", clip_ids=["a", "c"])
        moved = self.do("move", s, ctx=dict(snap=False), clip_ids=["a"], delta=30)
        self.assertEqual((of(moved, "a")["start"], of(moved, "c")["start"]), (30, 38))
        copied = self.do("duplicate", s, clip_ids=["a"])
        self.assertEqual(sorted(sum(c.get("group") == g for c in copied["clips"]) for g in {c["group"] for c in copied["clips"] if c.get("group")}), [2, 2])
        self.assertFalse(any("group" in c for c in self.do("ungroup", s, clip_ids=["a"])["clips"]))


class TakeTests(Ops):
    def test_takes_keep_place_and_follow_trims(self):
        s = self.do("add_take", clip_id="b", media_id="w", **{"in": 1})
        self.assertEqual((of(s, "b")["mediaId"], of(s, "b")["in"], spans(s)), ("w", 1, spans(self.s)))
        s = self.do("ripple", s, clip_id="b", edge="in", delta=1)
        s = self.do("take", s, clip_id="b", index=0)
        self.assertEqual((of(s, "b")["mediaId"], of(s, "b")["in"], of(s, "b")["out"]), ("v", 11, 14))
        with self.assertRaisesRegex(ValueError, "does not cover"):
            self.do("add_take", clip_id="b", media_id="w", **{"in": 5})

    def test_multicam_cuts_and_changes_camera(self):
        self.s["media"] += [dict(id="x", kind="video", duration=20)]
        s = self.do("multicam", angles=[dict(media_id="v", offset=0), dict(media_id="x", offset=2.5)], start=0, stop=9, sound="v",
                    cuts=[dict(at=3, media_id="x"), dict(at=6, media_id="v")])
        rows = sorted((c for c in s["clips"] if c["track"] == "V1" and c["start"] < 9), key=lambda c: c["start"])
        self.assertEqual([(c["mediaId"], c["start"], c["in"], c["out"], c["muted"]) for c in rows], [("v", 0, 0, 3, True), ("x", 3, .5, 3.5, True), ("v", 6, 6, 9, True)])
        sound = of(s, self.info["sound"])
        self.assertEqual((sound["mediaId"], sound["start"], sound["in"], sound["out"], sound["kind"]), ("v", 0, 0, 9, "audio"))
        s = self.do("take", s, clip_id=rows[2]["id"], index=1)
        self.assertEqual((of(s, rows[2]["id"])["mediaId"], of(s, rows[2]["id"])["in"]), ("x", 3.5))
        with self.assertRaisesRegex(ValueError, "Camera 2 does not cover"):
            self.do("multicam", angles=[dict(media_id="v"), dict(media_id="x", offset=2.5)], start=0, stop=9, cuts=[dict(at=1, media_id="x")])


class NestTests(Ops):
    def video(self):
        """main (current): a, b, c. intro: a title over a 4 s clip played at double speed, with music."""
        intro = [dict(clip("i1", "M", 0, 0, 4), speed=2), clip("i2", "M", 2, 10, 12, fadeIn=1), dict(clip("it", "T", 1, 0, 2, media=None), kind="text", text="Intro"),
                 clip("im", "S", 0, 0, 4, media="m", volume=.5)]
        s = state()
        s["clips"] = s["clips"][:3]
        s.update(seqCur="main", exports={}, seqs=[
            dict({k: copy.deepcopy(s[k]) for k in tl.SK}, id="main", name="Main"),
            dict({k: copy.deepcopy(s[k]) for k in tl.SK}, id="intro", name="Intro", clips=intro, lanes=[dict(id="T"), dict(id="M", main=True), dict(id="S")]),
            dict({k: copy.deepcopy(s[k]) for k in tl.SK}, id="other", name="Other")])
        return s

    def flat(self, s, ident="main"):
        seq = ops.resolved(s, ident)
        self.assertFalse(any(c.get("kind") in ("seq", "adjust", "audio") for c in seq["clips"]))
        return seq, {c["id"].split(".")[-1]: c for c in seq["clips"]}

    def test_an_ordinary_video_is_unchanged(self):
        s = self.video()
        self.assertEqual(ops.resolved(s, "other"), s["seqs"][2])
        self.assertIsNone(ops.resolved(s, "gone"))

    def test_an_intro_in_front(self):
        s = self.do("insert", self.video(), sequence_id="intro", at=0)
        self.assertEqual([r[1:] for r in spans(s)], [(0, 4), (4, 8), (8, 12), (12, 16)])
        seq, by = self.flat(s)
        self.assertEqual([(by[k]["start"], round(tl.end(by[k]), 6)) for k in ("i1", "i2", "it", "im", "a")], [(0, 2), (2, 4), (1, 3), (0, 4), (4, 8)])
        self.assertEqual(by["i1"]["track"], "V1")
        order = [l["id"] for l in seq["lanes"]]
        self.assertLess(order.index(by["it"]["track"]), order.index("V1"))
        self.assertGreater(order.index(by["im"]["track"]), order.index("V1"))

    def test_trimmed_faster_and_quieter(self):
        s = self.do("insert", self.video(), sequence_id="intro", at=0, **{"in": 1, "out": 3})
        ident = next(c["id"] for c in s["clips"] if c.get("seqId"))
        tl.clip_patch(s, ident, dict(speed=2, volume=.5))
        _, by = self.flat(s)
        self.assertEqual((by["i1"]["start"], by["i1"]["in"], by["i1"]["out"], by["i1"]["speed"]), (0, 2, 4, 4))
        self.assertEqual((by["i2"]["start"], by["i2"]["fadeIn"], by["i2"]["out"], by["im"]["volume"]), (.5, .5, 11, .25))
        self.assertAlmostEqual(max(tl.end(by[k]) for k in ("i1", "i2", "it", "im")), 1)
        with self.assertRaisesRegex(ValueError, "nested video"):
            tl.clip_patch(s, ident, dict(rot=5))

    def test_limits_come_from_the_nested_video(self):
        s = self.do("insert", self.video(), sequence_id="intro", at=0, out=2)
        ident = next(c["id"] for c in s["clips"] if c.get("seqId"))
        s = self.do("ripple", s, clip_id=ident, delta=99)
        self.assertEqual(self.info["applied"], 2)

    def test_no_video_inside_itself(self):
        with self.assertRaisesRegex(ValueError, "never end"):
            self.do("insert", self.video(), sequence_id="main", at=0)
        s = self.video()
        s["seqs"][1]["clips"].append(dict(clip("deep", "M", 4, 0, 4, media=None), kind="seq", seqId="main"))
        with self.assertRaisesRegex(ValueError, "never end"):
            self.do("insert", s, sequence_id="intro", at=0)
        s["clips"].append(dict(clip("loop", "V1", 12, 0, 4, media=None), kind="seq", seqId="intro"))
        with self.assertRaisesRegex(ValueError, "itself inside"):
            ops.resolved(s, "main")

    def test_another_shape_and_a_video_in_use_are_refused(self):
        s = self.do("insert", self.video(), sequence_id="intro", at=0)
        with self.assertRaisesRegex(ValueError, "plays inside Main"):
            tl.sequence_action(s, "delete", dict(sequence_id="intro"))
        s["seqs"][1]["aspect"] = "9:16"
        with self.assertRaisesRegex(ValueError, "another shape"):
            ops.resolved(s, "main")

    def test_nesting_clips_changes_nothing_you_see(self):
        s = self.video()
        s["clips"] += [clip("music", "A1", 4, 0, 5, media="m"), dict(clip("title", "T1", 5, 0, 2, media=None), kind="text", text="Hi")]
        nested = self.do("nest", s, clip_ids=["b", "c", "music", "title"], name="Middle")
        self.assertEqual([r[1:] for r in spans(nested)], [(0, 4), (4, 12)])
        self.assertEqual(nested["seqs"][-1]["name"], "Middle")
        look = lambda rows: sorted((c["mediaId"] or c["text"], round(c["start"], 4), round(tl.end(c), 4), c["in"], c["volume"]) for c in rows)
        self.assertEqual(look(ops.resolved(nested, "main")["clips"]), look(s["clips"]))
        with self.assertRaisesRegex(ValueError, "in between"):
            self.do("nest", s, clip_ids=["a", "c"])

    def test_adjustment_reaches_only_what_is_below_and_in_time(self):
        s = self.video()
        s = self.do("place_text", s, preset_id="title", time=0)
        s = self.do("adjustment", s, start=3, stop=6, track="T1", fx=[dict(id="glow", params=dict(radius=2), anim=[dict(t=0, mix=0), dict(t=3, mix=1)]), dict(id="flash", start=.5, end=.7)])
        _, by = self.flat(s)
        a, b = by["a"]["fx"], by["b"]["fx"]
        self.assertEqual((a[0]["start"], a[0]["end"], a[0]["anim"]), (3, 4, [dict(t=3, mix=0), dict(t=6, mix=1)]))
        self.assertEqual((a[1]["start"], round(a[1]["end"], 6)), (3.5, 3.7))
        self.assertEqual((b[0].get("start"), b[0]["end"], len(b)), (None, 2, 1))
        self.assertAlmostEqual(b[0]["anim"][0]["mix"], 1 / 3, places=3)
        self.assertNotIn("fx", by["c"])

    def test_adjustment_inside_a_nested_video_stays_there(self):
        s = self.video()
        s["seqs"][1]["clips"].append(dict(clip("adj", "T", 3, 0, 1, media=None), kind="adjust", fx=[dict(id="glow")]))
        s = self.do("insert", s, sequence_id="intro", at=0, track="T1")
        _, by = self.flat(s)
        self.assertTrue(by["i2"]["fx"])
        self.assertNotIn("fx", by["a"])

    def test_detached_sound_plays_without_a_picture(self):
        s = self.do("detach_sound", self.video(), clip_id="b")
        seq, _ = self.flat(s)
        sound = next(c for c in seq["clips"] if c["id"] == self.info["sound"])
        lane = tl.lane(seq, sound["track"])
        self.assertEqual((lane["hide"], lane.get("mute", False), sound["mediaId"]), (True, False, "v"))

    @unittest.skipUnless(FFMPEG, "needs Ducky's FFmpeg")
    def test_the_export_plays_it(self):
        """FFmpeg renders the project: red and green are the nested intro, blue follows; its detached sound is heard,
        not seen; an adjustment clip takes the colour out of the last half second."""
        s = self.video()
        s["seqs"][1].update(clips=[clip("i1", "M", 0, 0, 1, media="red"), clip("i2", "M", 1, 0, 1, media="green")], lanes=[dict(id="M", main=True)])
        s.update(clips=[clip("own", "V1", 0, 0, 1, media="blue")], lanes=[dict(id="V1", main=True)],
                 media=[dict(id=n, asset_ref=n, kind="video", duration=2, w=320, h=180, fps="30", has_audio=True) for n in ("red", "green", "blue")])
        s = self.do("insert", s, sequence_id="intro", at=0)
        s = self.do("detach_sound", s, clip_id="own")
        s = self.do("adjustment", s, start=2.5, stop=3, fx=[dict(id="bw")])
        request = make_request(dict(id="p", revision=1, video=s), "main", "webm")
        self.assertEqual(request["range"]["duration"], 3)
        with tempfile.TemporaryDirectory() as folder:
            paths = {}
            for name, hertz in (("red", 300), ("green", 300), ("blue", 300)):
                paths[name] = str(Path(folder) / (name + ".mp4"))
                subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=%s:s=320x180:r=30:d=2" % name, "-f", "lavfi", "-i", "sine=%d:d=2" % hertz,
                                "-c:v", "mpeg4", "-q:v", "2", "-c:a", "aac", paths[name]], check=True, creationflags=HIDDEN)
            plan = compile_graph(request, paths)
            sound = Path(folder) / "sound.raw"
            done = subprocess.run([FFMPEG, "-v", "error", *plan["input_arguments"], "-filter_complex", plan["filter_complex"].replace("[vout]", "[big]") + ";[big]fps=2,scale=1:1,format=rgb24[vout]",
                                   "-map", "[vout]", "-f", "rawvideo", "-", "-map", "[aout]", "-ac", "1", "-ar", "8000", "-f", "s16le", str(sound)], capture_output=True, creationflags=HIDDEN)
            self.assertEqual(done.returncode, 0, done.stderr[-600:])
            from array import array
            heard = array("h", sound.read_bytes())
        frames = [done.stdout[i:i + 3] for i in range(0, len(done.stdout), 3)]
        self.assertEqual([max(range(3), key=lambda k: f[k]) for f in frames[:5]], [0, 0, 1, 1, 2])
        self.assertGreater(max(frames[4]) - min(frames[4]), 150)
        self.assertLess(max(frames[5]) - min(frames[5]), 12, frames[5])
        for second in range(3):
            self.assertGreater(max(heard[second * 8000 + 2000:second * 8000 + 6000]), 500)


class AlignTests(unittest.TestCase):
    def curve(self, seconds, seed):
        import random
        rng, out, level = random.Random(seed), [], .01
        for _ in range(int(seconds * align.RATE)):
            level = level * .97 + (rng.random() * .6 if rng.random() < .01 else 0) + .0003
            out.append(level)
        return out

    def test_finds_the_start_of_the_second_recording(self):
        scene = self.curve(60, 1)
        for lead in (0, 3.215, 17.5):
            cut = int(lead * align.RATE)
            quieter = [v * .2 + .0005 for v in scene[cut:cut + 35 * align.RATE]]
            found = align.offset(scene, quieter)
            self.assertAlmostEqual(found["offset"], lead, delta=.011)
            self.assertGreater(found["confidence"], .5)
            self.assertAlmostEqual(align.offset(quieter, scene)["offset"], -lead, delta=.011)

    @unittest.skipUnless(FFMPEG, "needs Ducky's FFmpeg")
    def test_reads_real_files(self):
        beats = "+".join("between(t,%s,%s)" % (at, at + .08) for at in (1.1, 2.7, 3.05, 5.6, 7.9, 8.3, 11.2, 13.9, 14.4))
        with tempfile.TemporaryDirectory() as folder:
            whole, late = Path(folder) / "a.wav", Path(folder) / "b.m4a"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "aevalsrc='(%s)*sin(2*PI*500*t)+0.01*sin(2*PI*200*t)':d=16:s=48000" % beats, str(whole)], check=True, creationflags=HIDDEN)
            subprocess.run([FFMPEG, "-v", "error", "-ss", "2.4", "-i", str(whole), "-af", "volume=0.3", "-c:a", "aac", str(late)], check=True, creationflags=HIDDEN)
            found = align.offset(align.loudness(FFMPEG, whole, HIDDEN), align.loudness(FFMPEG, late, HIDDEN))
        self.assertAlmostEqual(found["offset"], 2.4, delta=.03)

    def test_says_when_it_can_not_tell(self):
        found = align.offset(self.curve(40, 1), self.curve(40, 2))
        self.assertTrue(found["offset"] is None or found["confidence"] < .5, found)
        self.assertIsNone(align.offset([.001] * 4000, [.001] * 4000)["offset"])

    def test_measures_drift(self):
        scene = self.curve(200, 3)
        slow = [scene[int(i * 1.0005)] for i in range(int(len(scene) / 1.0005))]
        found = align.offset(scene, slow)
        self.assertAlmostEqual(abs(found["drift"]), .1, delta=.03)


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
        s = self.do("track_patch", track="A1", name=" Music ", color="green", height=80)
        self.assertEqual(tl.lane(s, "A1"), dict(id="A1", name="Music", color="var(--green)", height=80))
        self.assertEqual(self.info["ranges"], [])
        s = self.do("track_patch", s, track="A1", name="", color="", height=0)
        self.assertEqual(tl.lane(s, "A1"), dict(id="A1"))
        for wrong in (dict(color="pink"), dict(height=20), dict(height=241), dict(name=3), {}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.do("track_patch", track="A1", **wrong)

    def test_solo_never_changes_an_export(self):
        clips = dict(V1=dict(solo=True))
        s = state(**clips)
        s.update(seqCur="q", seqs=[dict({k: s[k] for k in tl.SK}, id="q")], media=[dict(m, asset_ref=m["id"], fps="30", w=1280, h=720, has_audio=True) for m in s["media"]])
        s["clips"] = [c for c in s["clips"] if c.get("kind") != "text"]
        plans = []
        for solo in (True, False):
            tl.lane(s, "V1")["solo"] = solo
            plans.append(compile_graph(make_request(dict(id="p", revision=1, video=s), "q", "webm"), {m["id"]: m["id"] for m in s["media"]})["filter_complex"])
        self.assertEqual(*plans)


class CallTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture((contracts, edit, media, render))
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

    def test_track_changes_undo(self):
        revision, _ = self.now()
        for payload in (dict(name="Music"), dict(sync=True), dict(solo=True), dict(height=60)):
            done = self.call(self.pid, self.sid, "track_patch", dict(payload, track="A1"), expected_revision=self.now()[0])
            self.assertTrue(done["ok"], done)
            self.assertLessEqual(set(payload), set(tl.lane(done["item"]["video"], "A1")))
            undone = self.f.call("imk_timeline_undo", project_id=self.pid, sequence_id=self.sid, expected_revision=self.now()[0])
            self.assertEqual(tl.lane(undone["item"]["video"], "A1"), dict(id="A1"))

    def test_a_nested_video_through_the_real_call(self):
        other = next(q["id"] for q in self.f.core.get_project(self.pid)["video"]["seqs"] if q["id"] != self.sid)
        done = self.call(self.pid, self.sid, "nest", dict(clip_ids=["b", "c"], name="Middle"), expected_revision=self.now()[0])
        self.assertTrue(done["ok"], done)
        # The same nested video in a second one.
        again = self.call(self.pid, other, "insert", dict(sequence_id=done["sequence_id"], at=0), expected_revision=done["revision"])
        self.assertTrue(again["ok"], again)
        tools = ops.build(self.f.api, self.f.core, self.f.actions)
        for sid, length in ((self.sid, 12), (other, 8)):
            found = tools["imk_edit_resolved"](self.pid, sid)
            self.assertEqual((found["ok"], round(found["duration"], 3)), (True, length))

    def test_refusals(self):
        revision, _ = self.now()
        self.assertEqual(self.call(self.pid, self.sid, "roll", dict(clip_id="a", delta=1), expected_revision=revision - 1)["code"], "revision_conflict")
        self.assertEqual(self.call(self.pid, self.sid, "roll", dict(clip_id="a", delta=1), expected_revision=revision - 1, dry_run=True)["code"], "revision_conflict")
        self.assertIn("Available", self.call(self.pid, self.sid, "wobble")["error"])
        self.assertIn("roll", self.call()["actions"])


if __name__ == "__main__":
    unittest.main()
