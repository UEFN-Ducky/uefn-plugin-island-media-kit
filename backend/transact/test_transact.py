"""Many edits as one: tried without a trace, refused when stale, out of scope or hiding a protected thing, undone once."""
import copy
import importlib
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("transact_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["transact_checks"] = pkg
contracts = importlib.import_module("transact_checks.contracts")
edit = importlib.import_module("transact_checks.edit")
acceptance = importlib.import_module("transact_checks.contracts.acceptance")
transact = importlib.import_module("transact_checks.transact")
tl = importlib.import_module("transact_checks.edit.timeline")

ZOOM = [dict(t=3, scale=1), dict(t=3.5, scale=1.18, ease="inOut"), dict(t=6, scale=1.18), dict(t=395 / 60, scale=1, ease="inOut")]
SCOPE = dict(startFrame=180, endFrameExclusive=480)
TIMER = dict(name="hud.timer", rect=[.4, .1, .2, .08])


def clip(ident, media, track, start, a, b, **more):
    return dict(copy.deepcopy(tl.CLIP0), id=ident, mediaId=media, track=track, start=start, out=b, **{"in": a}, **more)


class Batch(unittest.TestCase):
    def setUp(self):
        f = self.f = acceptance.Fixture((contracts, edit))
        self.sid = f.sid

        def fill(doc):
            v = doc["video"]
            v["media"] = [dict(id="car", name="car.mp4", kind="video", w=1920, h=1080, duration=60.), dict(id="map", name="map.mp4", kind="video", w=1920, h=1080, duration=60.),
                          dict(id="song", name="song.wav", kind="audio", duration=60.)]
            v["lanes"] = [dict(id="V1", main=True, hide=False, mute=False, lock=False), dict(id="A1", hide=False, mute=False, lock=False)]
            v["clips"] = [clip("car-07", "car", "V1", 0, 0, 10), clip("map-01", "map", "V1", 10, 0, 5), clip("music", "song", "A1", 0, 0, 15)]
            v["markers"] = [2.]
            return doc
        self.assertTrue(f.core.mutate(f.pid, f.doc()["revision"], "fixture", fill)["ok"])
        # A tool of another feature, as the mixer will add it.
        def imk_audio_duck(project_id="", sequence_id="", depth=0., expected_revision=0, origin_id=""):
            """Lower the music."""
            def change(doc):
                if depth > 0:
                    raise ValueError("depth is zero or less")
                next(c for c in doc["video"]["clips"] if c["id"] == "music")["volume"] = .4
                return doc
            return f.core.mutate(project_id, expected_revision, "imk_audio_duck", change, origin_id)
        imk_audio_duck.__module__ = "transact_checks.audio.duck"
        self.actions = dict(f.actions, imk_audio_duck=imk_audio_duck)
        self.tools = transact.build(f.api, f.core, self.actions)
        self.rev = f.doc()["revision"]

    def run_batch(self, commands=None, mode="dry_run", op="pass-01", **kw):
        return self.tools["imk_edit_batch"](project_id=self.f.pid, base_revision=kw.pop("rev", self.f.doc()["revision"]), operation_id=op, mode=mode, commands=commands, **kw)

    def undo(self, op=""):
        return self.tools["imk_edit_batch_undo"](project_id=self.f.pid, operation_id=op)

    @staticmethod
    def videos(doc):
        """Every video as it opens: the row of the open one is only refreshed when it is saved."""
        return dict(doc["video"], seqs=tl.sequence_list(doc["video"]))

    def clips(self):
        return {c["id"]: c for c in self.f.doc()["video"]["clips"]}

    zoom = [dict(op="clip_patch", clip_id="car-07", patch=dict(anim=ZOOM))]

    def test_the_shortcut_zoom_is_tried_saved_and_undone_as_one(self):
        before = self.f.doc()
        docs = copy.deepcopy(self.f.data.docs)
        ask = dict(scope=SCOPE, protect=[TIMER, "captions.manual", "track.locked"], review_frames=[180, 210, 300, 360, 395, 479], fps=dict(fpsNum=60, fpsDen=1))
        r = self.run_batch(self.zoom, **ask)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.f.data.docs, docs, "a dry run stores nothing")
        self.assertEqual([row["clip_id"] for row in r["changes"]], ["car-07"])
        self.assertEqual(r["changes"][0]["scale"], [1, 1.18])
        self.assertGreaterEqual(r["time_range"]["start"], 3)
        self.assertLessEqual(r["time_range"]["end"], 395 / 60 + .001)
        scales = [row["clips"][0]["scale"] for row in r["review"]]
        self.assertEqual((scales[0], scales[1], scales[2], scales[3], scales[5]), (1, 1.18, 1.18, 1.18, 1))
        self.assertEqual(r["review"][2]["clips"][0]["source_time"], 5)
        self.assertEqual(r["warnings"], [])
        done = self.run_batch(mode="commit")
        self.assertTrue(done["ok"], done)
        self.assertEqual((done["revision"], self.f.doc()["revision"]), (self.rev + 1, self.rev + 1))
        self.assertEqual(len(self.clips()["car-07"]["anim"]), 4)
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(self.videos(self.f.doc()), self.videos(before))

    def test_a_zoom_that_hides_the_timer_offers_a_lower_one(self):
        corner = dict(name="hud.timer", rect=[.9, .05, .06, .06])
        r = self.run_batch(self.zoom, scope=SCOPE, protect=[corner], fps=60)
        self.assertEqual((r["ok"], r["code"]), (False, "protected"))
        found = r["problems"][0]
        # .96 of the picture's width leaves the frame above 1 / (2 * .46).
        self.assertAlmostEqual(found["highest_scale"], 1.08, delta=.01)
        self.assertTrue(3 < found["start"] < 3.5 and 6 < found["end"] < 6.6, found)
        lower = [dict(k, scale=min(k["scale"], found["highest_scale"])) for k in ZOOM]
        self.assertTrue(self.run_batch([dict(op="clip_patch", clip_id="car-07", patch=dict(anim=lower))], scope=SCOPE, protect=[corner], fps=60)["ok"])

    def test_many_commands_are_one_revision_and_one_undo(self):
        before = self.f.doc()
        commands = [dict(op="split", time=4, clip_ids=["car-07"], **{"as": "b"}), dict(op="timeline.effect", clip_id="$b", preset_id="bw"),
                    dict(op="audio.duck", depth=-8), dict(op="place_text", time=4, preset_id="title")]
        r = self.run_batch(commands)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.f.doc(), before)
        done = self.run_batch(commands, "commit")
        self.assertTrue(done["ok"], done)
        clips, second = self.clips(), r["commands"][0]["new_clips"][0]
        self.assertEqual((clips[second]["effect"], clips["music"]["volume"], self.f.doc()["revision"]), ("bw", .4, self.rev + 1))
        self.assertEqual(len(self.f.records[-1:]), 1)
        self.assertEqual(self.f.records[-1]["command"], "imk_edit_batch")
        self.assertTrue(self.undo("pass-01")["ok"])
        self.assertEqual(self.videos(self.f.doc()), self.videos(before))

    def test_precise_edits_take_part_and_say_when_the_footage_ended(self):
        r = self.run_batch([dict(op="roll", clip_id="car-07", delta=1), dict(op="slip", clip_id="map-01", delta=90), dict(op="lift", start=1, stop=2, tracks=["V1"])], "commit")
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["commands"][1]["limited"])
        self.assertEqual((self.clips()["map-01"]["start"], self.clips()["map-01"]["out"]), (11, 60))
        self.assertIn("gap", [w["code"] for w in r["warnings"]])
        self.assertTrue(self.undo()["ok"])
        self.assertIn("Command 1", self.run_batch([dict(op="imk_edit_ops", action="roll")], op="x")["error"])

    def test_one_bad_command_leaves_everything_as_it_was(self):
        docs = copy.deepcopy(self.f.data.docs)
        for bad in (dict(op="audio.duck", depth=3), dict(op="clip_patch", clip_id="nope", patch={}), dict(op="move"), dict(op="imk_project_delete"), dict(op="attest", index=0, value=True),
                    dict(op="timeline.undo"), "text", dict(op="imk_trailer_build")):
            r = self.run_batch(self.zoom + [bad], "commit")
            self.assertEqual((r["ok"], r["code"]), (False, "invalid_edit"), (bad, r))
            self.assertIn("Command 2", r["error"])
        self.assertIn("not allowed", self.run_batch([dict(op="imk_sequence_new")], "commit")["error"])
        def imk_audio_rename(project_id="", expected_revision=0):
            return self.f.core.mutate(project_id, expected_revision, "imk_audio_rename", lambda doc: dict(doc, name="Other"))
        imk_audio_rename.__module__ = "transact_checks.audio.duck"
        self.actions["imk_audio_rename"] = imk_audio_rename
        r = self.run_batch([dict(op="audio.rename")], "commit")
        self.assertIn("one video", r["error"])
        self.assertEqual(self.f.data.docs, docs)

    def test_a_stale_revision_is_refused_with_the_difference(self):
        self.assertTrue(self.run_batch(self.zoom)["ok"])
        self.assertTrue(self.f.edit("clip_patch", dict(clip_id="map-01", patch=dict(volume=.2)))["ok"])
        r = self.run_batch(self.zoom, "commit", rev=self.rev)
        self.assertEqual((r["ok"], r["code"], r["revision"]), (False, "revision_conflict", self.rev + 1))
        self.assertEqual(r["changed_since"][0]["changes"][0]["clip_id"], "map-01")
        self.assertEqual(r["changed_since"][0]["changes"][0]["fields"], dict(volume=[1, .2]))
        self.assertNotIn("anim", self.clips()["car-07"])
        # Never tried here: the difference comes from what was saved since.
        r = self.run_batch(self.zoom, op="pass-02", rev=self.rev)
        self.assertEqual(r["changed_since"][0]["changes"][0]["clip_id"], "map-01")
        # Older than this session: said so, never guessed.
        self.assertIsNone(self.run_batch(self.zoom, op="pass-03", rev=0)["changed_since"])
        self.assertTrue(self.run_batch(self.zoom, "commit")["ok"], "the same edit works on the new revision")
        self.assertEqual(self.clips()["map-01"]["volume"], .2)

    def test_the_same_operation_returns_its_first_result(self):
        first = self.run_batch(self.zoom, "commit")
        again = self.run_batch(self.zoom, "commit", rev=self.rev)
        self.assertTrue(again["repeated"])
        self.assertEqual({k: again[k] for k in first}, first)
        self.assertEqual(self.f.doc()["revision"], self.rev + 1)
        other = self.run_batch([dict(op="marker_add", time=1)], "commit")
        self.assertEqual((other["ok"], other["code"]), (False, "operation_changed"))
        self.undo()
        self.assertTrue(self.run_batch(self.zoom, "commit")["undone"])
        self.assertTrue(self.undo("pass-01")["repeated"])
        self.assertEqual(self.undo()["code"], "not_found")

    def test_a_crash_before_the_receipt_does_not_edit_twice(self):
        move = [dict(op="split", time=4, clip_ids=["car-07"])]
        self.run_batch(move, "commit")
        key = "edit_batch." + self.f.pid + ".pass-01"
        self.f.data.docs[key]["state"] = "saving"
        fresh = transact.build(self.f.api, self.f.core, self.actions)
        r = fresh["imk_edit_batch"](project_id=self.f.pid, base_revision=self.rev + 1, operation_id="pass-01", mode="commit", commands=move)
        self.assertTrue(r["repeated"])
        self.assertEqual(self.f.doc()["revision"], self.rev + 1)

    def test_the_scope_is_kept_or_a_bigger_one_is_asked_for(self):
        r = self.run_batch([dict(op="delete", clip_ids=["car-07"], ripple=True)], scope=SCOPE, fps=60)
        self.assertEqual((r["ok"], r["code"]), (False, "outside_scope"))
        self.assertEqual(r["problems"][0]["needs_scope"], dict(start=0, end=15))
        # A cut alone looks the same; a trim changes only the part that went away.
        self.assertIsNone(self.run_batch([dict(op="split", time=4, clip_ids=["car-07"])], op="cut")["time_range"])
        trim = self.run_batch([dict(op="trim_right", clip_id="map-01", delta=-1)], op="trim", scope=dict(start=13.9, end=15))
        self.assertTrue(trim["ok"], trim)
        self.assertEqual(trim["time_range"], dict(start=14, end=15))
        self.assertEqual(self.run_batch([dict(op="track_toggle", track="A1", key="mute")], op="mute", scope=dict(start=1, end=2))["code"], "outside_scope")
        self.assertTrue(self.run_batch([dict(op="marker_add", time=9)], op="mark", scope=dict(start=1, end=2))["ok"])

    def test_locked_and_protected_things_stay(self):
        r = self.run_batch(self.zoom, protect=["clip:car-07"])
        self.assertEqual(r["problems"][0]["protect"], "clip:car-07")
        self.assertEqual(self.run_batch(self.zoom, protect=["track:V1"])["code"], "protected")
        r = self.run_batch(self.zoom, protect=["hud.timer"])
        self.assertIn("rect", r["error"])
        self.f.edit("track_toggle", dict(track="V1", key="lock"))
        r = self.run_batch([dict(op="track_toggle", track="V1", key="lock")] + self.zoom)
        self.assertEqual((r["code"], r["problems"][0]["protect"]), ("protected", "track.locked"))

    def test_a_caption_a_person_corrected_is_kept(self):
        speech = importlib.import_module("transact_checks.speech").build(self.f.api, self.f.core, self.actions)
        self.actions.update(speech)
        srt = "1\n00:00:01,000 --> 00:00:02,000\nnight rider\n\n2\n00:00:03,000 --> 00:00:04,000\nlets go\n"
        self.assertTrue(speech["imk_captions_import"](project_id=self.f.pid, text=srt)["ok"])
        first, second = [c["cue"] for c in speech["imk_captions_get"](project_id=self.f.pid)["captions"]]
        self.assertTrue(speech["imk_captions_edit"](project_id=self.f.pid, cue_id=first, text="Knightrider")["ok"])
        docs = copy.deepcopy(self.f.data.docs)
        r = self.run_batch([dict(op="captions.edit", cue_id=first, text="night rider")], protect=["captions.manual"])
        self.assertEqual([(p["protect"], p["caption"]) for p in r["problems"]], [("captions.manual", first)])
        fix = [dict(op="captions.edit", cue_id=second, text="Let's go!")]
        r = self.run_batch(fix, op="fix", protect=["captions.manual"], scope=dict(start=3, end=4))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["time_range"], dict(start=3, end=4))
        self.assertEqual(self.f.data.docs, docs)
        self.assertEqual(self.run_batch(fix, op="fix2", protect=["captions"])["code"], "protected")
        self.assertTrue(self.run_batch(mode="commit", op="fix")["ok"])
        self.assertTrue(self.undo("fix")["ok"])
        self.assertEqual([c["text"] for c in speech["imk_captions_get"](project_id=self.f.pid)["captions"]], ["Knightrider", "lets go"])
        for refused in ("imk_transcribe", "imk_captions_get", "imk_captions_translate"):
            self.assertIn("not allowed", self.run_batch([dict(op=refused)], op="x")["error"])

    def with_features(self):
        """The tools of the other features, as the kit registers them."""
        def imk_timeline_batch(project_id="", sequence_id="", steps=None, origin_id=""):
            for step in steps:
                done = self.actions["imk_timeline_apply"](project_id=project_id, sequence_id=sequence_id, expected_revision=self.f.core.get_project(project_id)["revision"], origin_id=origin_id, **step)
                if not done["ok"]:
                    break
            return done
        self.actions["imk_timeline_batch"] = imk_timeline_batch
        self.actions.pop("imk_audio_duck")
        for name in ("transform", "retime", "transitions", "audio", "masks"):
            self.actions.update(importlib.import_module("transact_checks." + name).build(self.f.api, self.f.core, self.actions))

    def test_the_tools_of_every_feature_take_part_without_a_trace(self):
        self.with_features()
        self.f.edit("clip_patch", dict(clip_id="map-01", patch=dict(volume=.2)))
        before, docs = self.f.doc(), copy.deepcopy(self.f.data.docs)
        commands = [dict(op="clip.transform", clip_ids=["car-07"], crop=dict(l=.1), width=1.2), dict(op="clip.align", clip_ids=["car-07"], to="left"),
                    dict(op="mask.set", clip_id="car-07", mask=dict(shape="ellipse", use="blur", x=.5, y=.5, w=.2, h=.2)), dict(op="key.set", clip_id="map-01", key=dict(color="#00c040")),
                    dict(op="transition.set", clip_id="map-01", name="cross", align="start", seconds=1), dict(op="audio.set", target="A1", gain_db=-6),
                    dict(op="clip.retime", clip_id="map-01", reverse=True)]
        r = self.run_batch(commands)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.f.data.docs, docs)
        # The person's own step-by-step undo does not know what was only tried.
        self.assertTrue(self.f.edit("undo")["ok"])
        self.assertEqual(self.clips()["map-01"]["volume"], 1)
        self.assertTrue(self.f.edit("clip_patch", dict(clip_id="map-01", patch=dict(volume=.2)))["ok"])
        before = self.f.doc()
        done = self.run_batch(commands, "commit")
        self.assertTrue(done["ok"], done)
        self.assertEqual(self.f.doc()["revision"], before["revision"] + 1)
        car, plan = self.clips()["car-07"], self.clips()["map-01"]
        self.assertEqual((car["crop"]["l"], car["sx"], len(car["masks"]), plan["rev"], plan["trans"], plan["key"]["color"]), (.1, 1.2, 1, True, "cross", "#00c040"))
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(self.videos(self.f.doc()), self.videos(before))
        self.assertIn("not allowed", self.run_batch([dict(op="track.start", clip_id="car-07", what="camera")], op="t")["error"])

    def test_a_protected_picture_part_is_seen_through_crop_and_stretch(self):
        self.with_features()
        corner = dict(name="hud.timer", rect=[.9, .05, .06, .06])
        change = lambda **kw: self.run_batch([dict(op="clip.transform", clip_ids=["car-07"], **kw)], op="x" + str(abs(hash(str(kw)))), protect=[corner])
        self.assertTrue(change(crop=dict(l=.3))["ok"])
        self.assertTrue(change(crop=dict(r=.04))["ok"])
        r = change(crop=dict(r=.05))
        self.assertEqual(r["code"], "protected")
        self.assertIn("crop cuts", r["problems"][0]["text"])
        self.assertTrue(change(width=1.05)["ok"])
        self.assertEqual(change(width=1.2)["code"], "protected")
        self.assertTrue(change(width=1.2, height=.5, anchor=[1, .5])["ok"] is False, "the anchor alone moves nothing")
        self.assertEqual(change(corners=[[0, 0], [.3, 0], [0, 0], [0, 0]])["code"], "protected")
        self.assertTrue(change(corners=[[0, 0], [-.1, .1], [0, 0], [0, 0]])["ok"])

    def test_a_transition_touches_only_its_own_time_on_both_sides_of_the_cut(self):
        self.with_features()
        self.assertTrue(self.f.edit("clip_patch", dict(clip_id="map-01", patch={"in": 5, "out": 10}))["ok"])
        for align, start, end in (("start", 10, 11), ("center", 9.5, 10.5), ("end", 9, 10), ("hold", 10, 11)):
            r = self.run_batch([dict(op="transition.set", clip_id="map-01", align=align, seconds=1)], op=align, scope=dict(start=start, end=end))
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["time_range"], dict(start=start, end=end))
        self.assertTrue(self.run_batch([dict(op="transition.set", clip_id="map-01", align="center", seconds=1)], "commit", op="keep")["ok"])
        # The clip before still plays half a second behind the cut, and the later zoom has nothing to do with it.
        self.assertEqual(self.run_batch([dict(op="clip_patch", clip_id="car-07", patch=dict(sat=0))], op="grey")["time_range"], dict(start=0, end=10.5))
        self.assertLess(self.run_batch(self.zoom, op="zoom", fps=60)["time_range"]["end"], 7)

    def test_undo_keeps_later_edits_and_refuses_a_conflict(self):
        self.run_batch(self.zoom, "commit")
        self.f.edit("clip_patch", dict(clip_id="map-01", patch=dict(volume=.2)))
        self.assertTrue(self.undo()["ok"])
        self.assertEqual(self.clips()["map-01"]["volume"], .2)
        self.assertNotIn("anim", self.clips()["car-07"])
        self.run_batch(self.zoom, "commit", op="pass-02")
        self.f.edit("clip_patch", dict(clip_id="car-07", patch=dict(volume=.5)))
        r = self.undo("pass-02")
        self.assertEqual((r["ok"], r["code"], r["changed_since"][0]["clip_id"]), (False, "changed_since", "car-07"))
        self.assertIn("anim", self.clips()["car-07"])
        # A deleted clip only comes back while its place is free.
        self.run_batch([dict(op="delete", clip_ids=["map-01"])], "commit", op="pass-03")
        self.f.edit("place_media", dict(media_id="map", track="V1", time=11))
        self.assertEqual(self.undo("pass-03")["code"], "changed_since")

    def test_the_step_by_step_undo_never_wipes_a_batch(self):
        self.f.edit("clip_patch", dict(clip_id="map-01", patch=dict(volume=.2)))
        self.run_batch(self.zoom, "commit")
        self.assertFalse(self.f.edit("undo")["ok"])
        self.assertIn("anim", self.clips()["car-07"])

    def test_another_video_of_the_project_is_edited_without_switching(self):
        other = next(q["id"] for q in self.f.doc()["video"]["seqs"] if q["id"] != self.sid)
        add = [dict(op="place_media", media_id="car", time=0)]
        self.assertTrue(self.run_batch(add, "commit", sequence_id=other)["ok"])
        video = self.f.doc()["video"]
        self.assertEqual(video["seqCur"], self.sid)
        self.assertEqual(len(next(q for q in video["seqs"] if q["id"] == other)["clips"]), 1)
        self.assertEqual(len(video["clips"]), 3)
        self.assertTrue(self.undo()["ok"])

    def test_new_problems_are_warnings_and_a_reader_changes_nothing(self):
        r = self.run_batch([dict(op="move", clip_ids=["map-01"], delta=2)])
        self.assertIn("gap", [w["code"] for w in r["warnings"]])
        self.f.data.read_only = True
        self.assertEqual(self.run_batch(self.zoom)["code"], "scope_locked")

    def test_only_the_latest_receipts_are_kept(self):
        for i in range(23):
            self.assertTrue(self.run_batch([dict(op="marker_add", time=i + 3)], "commit", op="m%d" % i)["ok"])
        self.assertEqual(len(self.f.data.items("edit_batch.")), 20)


if __name__ == "__main__":
    unittest.main()
