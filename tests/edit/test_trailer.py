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


class DiscoverTests(unittest.TestCase):
    BRIEF = dict(BRIEF, style=dict(type="discover", mood="hype", look="original"))

    def test_discover_trailer_has_no_text_logo_or_end_card(self):
        s = state()
        draft = dict(sections=[dict(id="hook", text="KILLER CLOWN"), dict(id="end", text="PLAY NOW", length=4)])
        doc = trailer.plan(s, self.BRIEF, 24, seed=1, draft=draft)
        self.assertEqual([x["id"] for x in doc["sections"]], ["hook", "f1", "f2", "f3", "montage"])
        self.assertAlmostEqual(sum(x["length"] for x in doc["sections"]), 24, places=5)
        self.assertEqual({x["text"] for x in doc["sections"]}, {""})
        # A plan edited by hand after planning stays clean too.
        doc["sections"][0]["text"] = "TITLE"
        doc["sections"].append(dict(id="end", role="end", length=3., text="PLAY NOW"))
        out = trailer.apply(s, doc)
        tl.validate(out)
        self.assertFalse([c for c in out["clips"] if c.get("kind") == "text" or c.get("mediaId") == "logo"])
        self.assertAlmostEqual(tl.duration(out), 24, delta=.6)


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


VO_BRIEF = dict(BRIEF, ai_voiceover=True, voice="windows:David",
                idea="Build forts in seconds, battle your friends, and claim the golden crown")


class VoiceOverLineTests(unittest.TestCase):
    def test_feature_lines_are_whole_clauses(self):
        sections = [dict(id="hook", role="hook", length=2.1), dict(id="f1", role="feature", length=2.3),
                    dict(id="f2", role="feature", length=2.3), dict(id="f3", role="feature", length=2.3)]
        brief = dict(title="Sky Ducks", idea="Race across floating sky islands, grab golden eggs and claim the crown", island_code="", voice="")
        texts = [l["text"] for l in trailer.default_voiceover(sections, brief)]
        self.assertEqual(texts[1:], ["Race across floating sky islands.", "Grab golden eggs.", "Claim the crown."])
        for t in texts:
            self.assertNotIn(t.split()[-1].strip(".").lower(), trailer.DANGLING)

    def test_hook_never_cuts_the_title(self):
        sections = [dict(id="hook", role="hook", length=1.8), dict(id="end", role="end", length=3.)]
        lines = trailer.default_voiceover(sections, dict(title="Duck Island", island_code="", voice=""))
        self.assertEqual(lines[0]["text"], "Duck Island.")

    def test_built_in_lines_follow_the_sections(self):
        doc = trailer.plan(state(), VO_BRIEF, 30, seed=1)
        lines = doc["voiceover"]
        starts, total = trailer.section_starts(doc["sections"])
        by_section = {l["section_id"]: l for l in lines}
        self.assertEqual(by_section["hook"]["text"], "Welcome to Killer Clown.")
        self.assertAlmostEqual(by_section["hook"]["at"], .3)
        self.assertEqual([by_section[k]["text"] for k in ("f1", "f2", "f3")],
                         ["Build forts in seconds.", "Battle your friends.", "Claim the golden crown."])
        self.assertNotIn("montage", by_section, "the montage is left to the action")
        self.assertIn("2526-4374-4646", by_section["end"]["text"])
        for line in lines:
            self.assertEqual(line["voice"], "windows:David")
            self.assertEqual(set(line), {"id", "section_id", "text", "at", "voice"})
            self.assertTrue(0 <= line["at"] < total)
            section = next(s for s in doc["sections"] if s["id"] == line["section_id"])
            if line["section_id"] != "end":
                self.assertLessEqual(trailer.spoken_seconds(line["text"]), section["length"])
        # The end line starts early enough to finish with the video.
        self.assertLessEqual(by_section["end"]["at"] + trailer.spoken_seconds(by_section["end"]["text"]), total + .01)

    def test_features_win_over_the_idea_and_long_points_are_shortened(self):
        brief = dict(VO_BRIEF, features=["Twenty custom weapons with upgrade trees and rare skins to unlock", "Night raids"])
        doc = trailer.plan(state(), brief, 20, seed=1)
        lines = {l["section_id"]: l for l in doc["voiceover"]}
        self.assertTrue(lines["f1"]["text"].startswith("Twenty custom weapons"))
        f1 = next(s for s in doc["sections"] if s["id"] == "f1")
        self.assertLessEqual(trailer.spoken_seconds(lines["f1"]["text"]), f1["length"])
        self.assertEqual(lines["f2"]["text"], "Night raids.")
        self.assertNotIn("f3", lines)

    def test_no_lines_without_ai_voiceover_and_none_for_gameplay_videos(self):
        self.assertNotIn("voiceover", trailer.plan(state(), BRIEF, 24, seed=1))
        gameplay = trailer.plan(state(), dict(VO_BRIEF, video_type="gameplay_video"), 30)
        self.assertNotIn("voiceover", gameplay)

    def test_draft_lines_are_repaired_and_kept(self):
        draft = dict(voiceover=[dict(text="  Ready?  ", at=-4, section_id="nope"), dict(text="", at=3),
                                dict(text="Late line", at=999, voice="windows:Zira", media_id="m1"),
                                dict(text="By section", section_id="f2"), "junk"])
        doc = trailer.plan(state(), VO_BRIEF, 24, seed=1, draft=draft)
        lines = doc["voiceover"]
        starts, total = trailer.section_starts(doc["sections"])
        self.assertEqual([l["text"] for l in lines], ["Ready?", "By section", "Late line"])
        self.assertEqual((lines[0]["at"], lines[0]["section_id"]), (0, "hook"))
        self.assertAlmostEqual(lines[1]["at"], starts["f2"] + .25)
        self.assertEqual((lines[2]["at"], lines[2]["section_id"], lines[2]["voice"], lines[2]["media_id"]),
                         (round(total - .3, 2), "end", "windows:Zira", "m1"))
        self.assertEqual(len({l["id"] for l in lines}), 3)
        # An empty list keeps the video silent instead of bringing the built-in lines back.
        self.assertEqual(trailer.plan(state(), VO_BRIEF, 24, seed=1, draft=dict(voiceover=[]))["voiceover"], [])
        # The brief keeps the voice-over contract fields.
        brief = trailer.normalize_brief(dict(VO_BRIEF, models=dict(plan="", script="gpt-x", images="", other="x")))
        self.assertEqual((brief["ai_voiceover"], brief["voice"], brief["models"]), (True, "windows:David", dict(plan="", script="gpt-x", images="")))

    def test_build_places_spoken_lines_on_the_voice_over_track(self):
        s = state()
        s["media"] += [dict(id="l1", name="l1.wav", kind="audio", duration=2., asset_ref="r1", vo=dict(text="One", voice="", source="tts")),
                       dict(id="l2", name="l2.wav", kind="audio", duration=3., asset_ref="r2", vo=dict(text="Two", voice="", source="tts")),
                       dict(id="l3", name="l3.wav", kind="audio", duration=4., asset_ref="r3", vo=dict(text="Three", voice="", source="tts"))]
        draft = dict(voiceover=[dict(text="One", at=1, media_id="l1"), dict(text="Two", at=2, media_id="l2"),
                                dict(text="Three", at=23, media_id="l3"), dict(text="Unspoken", at=10)])
        doc = trailer.plan(s, VO_BRIEF, 24, seed=1, draft=draft)
        out = trailer.apply(s, doc)
        tl.validate(out)
        lane = next(l for l in out["lanes"] if l.get("vo"))
        main = next(i for i, l in enumerate(out["lanes"]) if l.get("main"))
        self.assertIs(out["lanes"][main + 1], lane, "the voice-over track sits right under the main track")
        lines = sorted((c for c in out["clips"] if c["track"] == lane["id"]), key=lambda c: c["start"])
        self.assertEqual([c["mediaId"] for c in lines], ["l1", "l2", "l3"])
        self.assertEqual(lines[0]["start"], 1)
        self.assertAlmostEqual(lines[1]["start"], 3.1, msg="the second line waits for the first")
        total = tl.duration(dict(clips=[c for c in out["clips"] if c["track"] != lane["id"]]))
        self.assertLessEqual(tl.end(lines[2]), total + 1e-6, "the last line is cut at the end of the video")
        self.assertGreater(lines[2]["fadeOut"], 0)
        music = next(c for c in out["clips"] if c.get("mediaId") == "music")
        self.assertLess(music["volume"], .5, "music ducks under the voice-over")


if __name__ == "__main__":
    unittest.main()
