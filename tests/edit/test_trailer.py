import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Auto Trailer planner and builder: structure, picking, GA skips, draft repair, layout."""
import unittest
from imk_runtime.edit import trailer, timeline as tl
from imk_runtime.edit.presets import lanes0


def scene(start, end, score, tag="Scene", flag=None):
    return dict(id="s" + str(start), start=start, end=end, tag=tag, score=score, flag=flag)


def state():
    scenes_a = [scene(i * 6, i * 6 + 6, 20 + (i * 13) % 80) for i in range(30)]
    scenes_a[3]["flag"] = "gunfire"
    scenes_a[4]["tag"] = "Lobby"
    scenes_b = [scene(i * 5, i * 5 + 5, 90 - (i * 7) % 60) for i in range(20)]
    return dict(
        clips=[], markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, lanes=lanes0(), aspect="16:9",
        media=[dict(id="a", name="a.mp4", kind="video", duration=180., scenes=scenes_a, asset_ref="ra"),
               dict(id="b", name="b.mp4", kind="video", duration=100., scenes=scenes_b, asset_ref="rb"),
               dict(id="music", name="bed.wav", kind="audio", duration=20., asset_ref="rm"),
               dict(id="logo", name="logo.png", kind="image", w=1440, h=608, asset_ref="rl")])


BRIEF = dict(title="Killer Clown", idea="High-energy gameplay trailer", island_code="2526-4374-4646",
             style=dict(type="gameplay", mood="hype", look="vibrant"), music_media_id="music", logo_media_id="logo")


class StructureTests(unittest.TestCase):
    def test_sections_sum_to_target(self):
        for target in (15, 24, 30):
            rows = trailer.structure(target, "gameplay")
            self.assertEqual([r["id"] for r in rows], ["hook", "f1", "f2", "f3", "montage", "end"])
            self.assertAlmostEqual(sum(r["length"] for r in rows), target, places=5)

    def test_candidates_skip_flagged_and_idle(self):
        rows, skipped = trailer.candidates(state())
        self.assertEqual(skipped["flagged"], 1)
        self.assertEqual(skipped["idle"], 1)
        self.assertFalse(any(r["media_id"] == "a" and r["start"] == 18 for r in rows))
        self.assertEqual(skipped["unanalysed"], [])


class PlanTests(unittest.TestCase):
    def test_plan_fills_every_section_and_never_reuses_a_scene(self):
        doc = trailer.plan(state(), BRIEF, 30, seed=1)
        self.assertEqual(doc["target"], 30)
        self.assertEqual(len(doc["sections"]), 6)
        used = []
        for section in doc["sections"]:
            if section["role"] == "end":
                self.assertEqual(section["shots"], [])
                self.assertEqual(section["text"], "2526-4374-4646")
                continue
            self.assertTrue(section["shots"], section["id"])
            for s in section["shots"]:
                self.assertGreaterEqual(s["out"] - s["in"], trailer.MIN_SHOT)
                used.append((s["media_id"], s["in"]))
        self.assertEqual(len(used), len(set(used)))
        self.assertEqual(doc["sections"][0]["text"], "Killer Clown")
        self.assertEqual(doc["skipped"], dict(flagged=1, idle=1))

    def test_high_energy_sections_pick_high_scores(self):
        doc = trailer.plan(state(), BRIEF, 30, seed=2)
        montage = next(s for s in doc["sections"] if s["id"] == "montage")
        features = [s for s in doc["sections"] if s["role"] == "feature"]
        montage_mean = sum(s["score"] for s in montage["shots"]) / len(montage["shots"])
        feature_mean = sum(s["score"] for sec in features for s in sec["shots"]) / sum(len(sec["shots"]) for sec in features)
        self.assertGreater(montage_mean, feature_mean)

    def test_seed_changes_the_picks(self):
        a = trailer.plan(state(), BRIEF, 30, seed=1)
        b = trailer.plan(state(), BRIEF, 30, seed=7)
        self.assertNotEqual([s["shots"] for s in a["sections"]], [s["shots"] for s in b["sections"]])

    def test_draft_is_honoured_and_repaired(self):
        draft = dict(planner="ai:test", sections=[
            dict(id="hook", name="Opening", length=4, cut_every=2, energy=.2, transition="iris", text="CLOWN TIME",
                 shots=[dict(media_id="b", **{"in": 5, "out": 7}), dict(media_id="zzz", **{"in": 0, "out": 2}),
                        dict(media_id="a", **{"in": 18.5, "out": 20})]),
            dict(id="montage", shots=[dict(media_id="a", **{"in": 500, "out": 503})]),
            dict(id="end", text="see you"),
        ])
        doc = trailer.plan(state(), BRIEF, 30, seed=1, draft=draft)
        hook = doc["sections"][0]
        self.assertEqual(hook["name"], "Opening")
        self.assertEqual(hook["length"], 4)
        self.assertEqual(hook["transition"], "iris")
        self.assertEqual(hook["text"], "CLOWN TIME")
        self.assertEqual([(s["media_id"], s["in"]) for s in hook["shots"]], [("b", 5)])  # unknown media and the flagged scene dropped
        montage = next(s for s in doc["sections"] if s["id"] == "montage")
        self.assertTrue(montage["shots"] and all(s["out"] <= 180 for s in montage["shots"]))  # out-of-range shot replaced by picks
        self.assertEqual(doc["planner"], "ai:test")
        self.assertEqual(doc["sections"][-1]["text"], "see you")

    def test_unanalysed_media_is_reported(self):
        s = state()
        s["media"][0]["scenes"] = None
        doc = trailer.plan(s, BRIEF, 24)
        self.assertEqual(doc["unanalysed"], ["a"])
        self.assertTrue(all(sh["media_id"] == "b" for sec in doc["sections"] for sh in sec["shots"]))


class ApplyTests(unittest.TestCase):
    def test_build_lays_shots_text_end_card_and_music(self):
        s = state()
        doc = trailer.plan(s, BRIEF, 30, seed=3)
        out = trailer.apply(s, doc)
        tl.validate(out)
        main = tl.main_id(out)
        video = [c for c in out["clips"] if c["track"] == main and c.get("mediaId") in ("a", "b")]
        texts = [c for c in out["clips"] if c.get("kind") == "text"]
        audio = [c for c in out["clips"] if c.get("mediaId") == "music"]
        logo = [c for c in out["clips"] if c.get("mediaId") == "logo"]
        self.assertTrue(video)
        self.assertEqual(len(audio), 1)
        self.assertEqual(len(logo), 1)
        self.assertTrue(any(c["text"] == "2526-4374-4646" for c in texts))
        self.assertTrue(any(c["text"] == "Killer Clown" for c in texts))
        self.assertAlmostEqual(tl.duration(out), 30, delta=.6)
        self.assertEqual(video[0]["trans"], "dipBlack")  # the hook fades in from black
        self.assertTrue(all(c["sat"] == 1.45 for c in video))  # the vibrant look
        self.assertEqual(out["vMode"], "trailer")
        self.assertEqual(len(out["lanes"]), 3)  # overlay, main, music
        # Every main-track shot sits on screen for its planned slice: speed = source span / slice.
        for c in video:
            self.assertGreaterEqual(c["speed"], .5)
            self.assertLessEqual(c["speed"], 4)

    def test_build_without_logo_or_music(self):
        s = state()
        brief = dict(BRIEF, logo_media_id=None, music_media_id=None, island_code="")
        doc = trailer.plan(s, brief, 20, seed=1)
        out = trailer.apply(s, doc)
        tl.validate(out)
        self.assertFalse([c for c in out["clips"] if c.get("mediaId") in ("logo", "music")])
        self.assertEqual(len(out["lanes"]), 2)
        self.assertTrue(any(c.get("kind") == "text" and c["text"] == "Killer Clown" and c["start"] > 15 for c in out["clips"]))


class GameplayAndVoiceTests(unittest.TestCase):
    def test_gameplay_plan_is_one_take_from_the_lobby(self):
        s = state()
        doc = trailer.plan(s, dict(BRIEF, video_type="gameplay_video"), 30)
        self.assertEqual(doc["kind"], "gameplay_video")
        self.assertEqual(len(doc["sections"]), 1)
        take = doc["sections"][0]["shots"][0]
        self.assertEqual(take["media_id"], "a")      # the longest recording
        self.assertEqual(take["in"], 0)              # opens at the start of capture
        self.assertEqual(take["out"], 30)
        out = trailer.apply(s, doc)
        tl.validate(out)
        self.assertEqual(len(out["clips"]), 1)
        self.assertEqual(out["vMode"], "gameplay")
        self.assertFalse([c for c in out["clips"] if c.get("kind") == "text"])

    def test_gameplay_draft_can_choose_recording_and_start(self):
        s = state()
        doc = trailer.plan(s, dict(BRIEF, video_type="gameplay_video"), 20, draft=dict(take={"media_id": "b", "in": 12}))
        take = doc["sections"][0]["shots"][0]
        self.assertEqual((take["media_id"], take["in"], take["out"]), ("b", 12, 32))

    def test_voice_over_plays_on_its_own_lane_and_music_ducks(self):
        s = state()
        s["media"].append(dict(id="vo", name="vo.wav", kind="audio", duration=9., asset_ref="rv"))
        doc = trailer.plan(s, dict(BRIEF, voice_media_id="vo"), 24, seed=1)
        out = trailer.apply(s, doc)
        tl.validate(out)
        vo = [c for c in out["clips"] if c.get("mediaId") == "vo"]
        music = [c for c in out["clips"] if c.get("mediaId") == "music"]
        self.assertEqual(len(vo), 1)
        self.assertNotEqual(vo[0]["track"], music[0]["track"])
        self.assertLess(music[0]["volume"], .5)

    def test_clip_ends_never_pass_the_file(self):
        s = state()
        s["media"].append(dict(id="vo", name="vo.wav", kind="audio", duration=5.7829, asset_ref="rv"))
        doc = trailer.plan(s, dict(BRIEF, voice_media_id="vo"), 24, seed=1)
        out = trailer.apply(s, doc)
        tl.validate(out)
        vo = [c for c in out["clips"] if c.get("mediaId") == "vo"][0]
        self.assertLessEqual(vo["out"], 5.7829)


if __name__ == "__main__":
    unittest.main()
