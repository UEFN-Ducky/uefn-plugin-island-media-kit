"""AI jobs from the panel run as a Ducky agent chat: the task says exactly what to do with which tools,
the chat gets the picked model or agent, starts, and is shown; the image gateway explains failures."""
import ast
import copy
import importlib
from pathlib import Path
import re
import sys
import types
import unittest

pkg = types.ModuleType("agent_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["agent_checks"] = pkg
agents = importlib.import_module("agent_checks.automation.agents")
gateway = importlib.import_module("agent_checks.gateway")
transact = importlib.import_module("agent_checks.transact")
trailer = importlib.import_module("agent_checks.edit.trailer")
tl = importlib.import_module("agent_checks.edit.timeline")
longform = importlib.import_module("agent_checks.transact.longform")
recipes = importlib.import_module("agent_checks.transact.recipes")
review = importlib.import_module("agent_checks.transact.review")
lanes0 = importlib.import_module("agent_checks.edit.presets").lanes0

PROJECT = {"id": "p1", "name": "Duck Island", "revision": 4, "video": {
    "seqCur": "s1", "seqs": [{"id": "s1", "name": "Trailer 1", "vMode": "trailer", "clips": []},
                             {"id": "s2", "name": "Gameplay 1", "vMode": "gameplay", "clips": [{"id": "c"}]}],
    "media": [{"id": "v1", "name": "lobby.mp4", "duration": 30.0}, {"id": "a1", "name": "beat.mp3", "duration": 90.0}]}}


class Data:
    def __init__(self): self.docs = {}
    def put(self, key, value): self.docs[key] = value
    def get(self, key): return self.docs.get(key)


class Core:
    def __init__(self): self.data = Data()
    def safe_id(self, value): return str(value)
    def get_project(self, pid): return PROJECT if pid == "p1" else None
    mutate = _store = save_project = None


class Tasks(unittest.TestCase):
    def test_make_video_task_names_everything_the_agent_needs(self):
        brief = dict(video_type="trailer", title="Sky Ducks", idea="race the sky", island_code="1234-5678-9012", target=22,
                     media_ids=["v1"], music_media_id="a1", ai_voiceover=True, voice="windows:David", image_gateway="openai.image",
                     style=dict(type="gameplay", mood="hype", look="vibrant"))
        task = agents.make_video_task(PROJECT, brief, "Sky Ducks · trailer")
        for needle in ("project_id p1", "NEW video named \"Sky Ducks · trailer\"", "lobby.mp4 (media_id v1, 30.0 s)", "beat.mp3",
                       "voice windows:David", "imk_trailer_build", "new_sequence=true", "imk_shots_start", "openai.image", "General Audience",
                       "imk_media_frames", "your own image generation", "imk_media_add_picture", "never stop before the video is built",
                       "build without it", "Discover upload wants plain gameplay"):
            self.assertIn(needle, task)

    def test_no_pictures_means_no_picture_step_in_the_brief(self):
        brief = dict(video_type="trailer", title="Sky Ducks", media_ids=["v1"], models=dict(images="none"))
        self.assertNotIn("End-card picture: make ONE", agents.make_video_task(PROJECT, brief, "Sky Ducks · trailer"))
        brief["models"]["images"] = "agent"
        task = agents.make_video_task(PROJECT, brief, "Sky Ducks · trailer")
        self.assertIn("End-card picture: make ONE yourself", task)
        self.assertIn("never call imk_gateway_generate", task, "no paid picture the person did not pick")

    def test_gameplay_task_has_no_text_music_or_voice(self):
        task = agents.make_video_task(PROJECT, dict(video_type="gameplay_video", media_ids=["v1"]), "Duck · gameplay")
        self.assertIn("one unedited take", task)
        self.assertNotIn("Voice-over:", task)

    def test_discover_trailer_task_keeps_the_picture_clean(self):
        brief = dict(video_type="trailer", title="Sky Ducks", media_ids=["v1"], logo_media_id="a1", style=dict(type="discover"))
        task = agents.make_video_task(PROJECT, brief, "Sky Ducks · trailer")
        self.assertIn("no text, titles, logos or end card", task)
        self.assertIn("never add text", task)
        self.assertNotIn("End-card logo or picture", task)
        self.assertNotIn("End-card picture: make ONE", task)
        self.assertNotIn("cut for sharing", task)
        self.assertIn('style.type "discover"', agents.fix_issues_task(PROJECT, PROJECT["video"]["seqs"][0], []))

    def test_fix_task_lists_the_checks_and_leaves_the_rules_to_the_person(self):
        task = agents.fix_issues_task(PROJECT, PROJECT["video"]["seqs"][0], [dict(label="Length 15–30 seconds", detail="0.0s")])
        self.assertIn("Length 15–30 seconds: 0.0s", task)
        self.assertIn("The video is empty", task)
        self.assertIn("Never tick the General Audience confirmations", task)

    def test_picture_task_uses_the_chosen_gateway(self):
        task = agents.picture_task(PROJECT, dict(title="Sky Ducks"), "openai.image")
        self.assertIn('gateway_id="openai.image"', task)
        self.assertIn("dall-e-3", task)
        self.assertIn("imk_media_add_picture(project_id, asset_ref=", task)

    def test_picture_task_without_a_gateway_is_the_agents_own_drawing(self):
        task = agents.picture_task(PROJECT, dict(title="Sky Ducks"), "")
        self.assertIn('imk_media_add_picture(project_id, name="End card picture")', task)
        self.assertNotIn("imk_gateway_generate", task)


class Start(unittest.TestCase):
    def setUp(self):
        self.calls = []
        calls = self.calls
        class PanelApi:
            def create_conversation(self, folder_id, config=None):
                calls.append(("create", folder_id, config))
                return {"id": "chat1", "model": "gpt-6.1-sol", "coding_agent": "codex"}
        panel_api = types.ModuleType("frontend.ui_web.panel_api")
        panel_api.shared_panel_api = lambda: PanelApi()
        panel_api.cancel_agent = lambda cid: calls.append(("cancel", cid))
        modes = types.ModuleType("frontend.ui_web.agent_modes")
        modes.run_message = lambda cid, text, mode, model, **kw: calls.append(("run", cid, mode, text)) or "run1"
        modes.is_agent_running = lambda cid: True
        ui = types.ModuleType("frontend.ui_web")
        ui.panel_api, ui.agent_modes = panel_api, modes
        self.saved = {k: sys.modules.get(k) for k in ("frontend", "frontend.ui_web", "frontend.ui_web.panel_api", "frontend.ui_web.agent_modes")}
        sys.modules.update({"frontend": types.ModuleType("frontend"), "frontend.ui_web": ui,
                            "frontend.ui_web.panel_api": panel_api, "frontend.ui_web.agent_modes": modes})
        self.actions = agents.build(types.SimpleNamespace(), Core())

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    def test_start_opens_a_chat_with_the_picked_agent_and_runs_the_task(self):
        r = self.actions["imk_agent_start"](project_id="p1", job="make_video", brief=dict(title="Sky Ducks", media_ids=["v1"]), model="codex:gpt-6.1-sol")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["item"]["chat_id"], "chat1")
        create = next(c for c in self.calls if c[0] == "create")
        self.assertEqual(create[2]["favorite_models"], ["codex:gpt-6.1-sol"])
        self.assertTrue(create[2]["title"].startswith("Island Media Kit · Sky Ducks"))
        run = next(c for c in self.calls if c[0] == "run")
        self.assertEqual(run[2], "agent")
        self.assertIn("project_id p1", run[3])
        self.assertTrue(self.actions["imk_agent_status"](chat_id="chat1")["running"])
        self.actions["imk_agent_stop"](chat_id="chat1")
        self.assertIn(("cancel", "chat1"), self.calls)

    def test_unknown_job_is_refused_and_a_picture_needs_no_gateway(self):
        self.assertFalse(self.actions["imk_agent_start"](project_id="p1", job="hack")["ok"])
        r = self.actions["imk_agent_start"](project_id="p1", job="end_card_picture", brief=dict(title="Sky Ducks"))
        self.assertTrue(r["ok"], r)
        self.assertIn("image_gen__imagegen", next(c for c in self.calls if c[0] == "run")[3])


def footage(minutes=12, scene=20):
    """A sequence with two analysed recordings, one flagged and one lobby scene, and a short music bed."""
    half = minutes * 30
    rows = lambda ident: [dict(id=ident + str(i), start=i * scene, end=(i + 1) * scene, tag="Scene", score=20 + (i * 37) % 80, flag=None)
                          for i in range(half // scene)]
    a, b = rows("a"), rows("b")
    a[2]["flag"], a[0]["tag"] = "gunfire", "Lobby"
    return dict(clips=[], markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, lanes=lanes0(), aspect="16:9", media=[
        dict(id="a", name="a.mp4", kind="video", duration=float(half), scenes=a), dict(id="b", name="b.mp4", kind="video", duration=float(half), scenes=b),
        dict(id="music", name="bed.wav", kind="audio", duration=70.)])


def used_twice(doc):
    shots = [s for q in doc["sections"] for s in q["shots"]]
    return [(x, y) for i, x in enumerate(shots) for y in shots[:i]
            if x["media_id"] == y["media_id"] and min(x["out"], y["out"]) - max(x["in"], y["in"]) > .01]


class LongVideos(unittest.TestCase):
    def test_a_five_minute_plan_builds(self):
        s = footage()
        brief = dict(recipe="youtube", title="Sky Ducks", music_media_id="music", chapters=["The map", dict(title="First race", length=90), "The finish"])
        doc = trailer.plan(s, brief, 300, seed=1)
        self.assertAlmostEqual(doc["target"], 300, delta=3)
        self.assertEqual([q["name"] for q in doc["sections"] if q.get("chapter")], ["The map", "First race", "The finish"])
        self.assertEqual(used_twice(doc), [])
        self.assertEqual(doc["missing"], [])
        out = trailer.apply(s, doc)
        tl.validate(out)
        self.assertAlmostEqual(tl.duration(out), 300, delta=3)
        self.assertEqual({c["speed"] for c in out["clips"]}, {1})
        # Chapter times are the times of the finished video.
        self.assertEqual(doc["chapters"][0]["at"], 0)
        for ch in doc["chapters"][1:]:
            text = next(c for c in out["clips"] if c.get("text") == ch["title"])
            self.assertAlmostEqual(text["start"] - .15, ch["at"], delta=.02)
        self.assertEqual(out["markers"], [c["at"] for c in doc["chapters"]])
        # The short music bed is played again until the end.
        music = [c for c in out["clips"] if c.get("mediaId") == "music"]
        self.assertAlmostEqual(max(tl.end(c) for c in music), tl.duration(out), delta=.1)
        self.assertTrue(review.review(out, doc)[0]["clean"], review.review(out, doc)[0]["problems"])

    def test_a_plan_comes_back_unchanged(self):
        s = footage()
        for recipe, target in (("youtube", 300), ("podcast", 45), ("montage", 60), (None, 200)):
            doc = trailer.plan(s, dict(recipe=recipe, title="Sky"), target, seed=4)
            again = trailer.plan(s, doc["brief"], doc["target"], doc["seed"], None, copy.deepcopy(doc))
            for key in ("sections", "chapters", "target", "asked", "missing"):
                self.assertEqual(again[key], doc[key], (recipe, key))

    def test_every_recipe_plans_and_builds(self):
        self.assertEqual(len(recipes.RECIPES), 15)
        s = footage(60)
        for ident, row in recipes.RECIPES.items():
            self.assertAlmostEqual(sum(x[3] for x in row["sections"]), 1, msg=ident)
            doc = trailer.plan(s, dict(recipe=ident, title="Sky"), row["seconds"], seed=2)
            out = trailer.apply(s, doc)
            tl.validate(out)
            self.assertAlmostEqual(tl.duration(out), row["seconds"], delta=max(1.5, row["seconds"] * .03), msg=ident)
            self.assertEqual(out["aspect"], row.get("aspect", "16:9"), ident)
            self.assertFalse([c for c in out["clips"] if c.get("mediaId") == "a" and c["in"] < 60 and c["out"] > 40], ident + " shows a flagged scene")

    def test_podcast_short_keeps_talk_in_one_piece(self):
        doc = trailer.plan(footage(), dict(recipe="podcast", platform="Shorts", title="Duck talk"), 45, seed=1)
        self.assertEqual(doc["brief"]["aspect"], "9:16")
        topic = [q for q in doc["sections"] if q.get("chapter")]
        self.assertEqual(len(topic), 1)
        self.assertLessEqual(len(topic[0]["shots"]), 2)
        task = agents.make_video_task(PROJECT, dict(recipe="podcast", target=45), "Duck talk")
        self.assertIn("two-line captions", task)

    def test_too_little_footage_is_said_not_stretched(self):
        s = footage(2)
        doc = trailer.plan(s, dict(recipe="youtube"), 300, seed=1)
        self.assertLess(doc["target"], 120)
        self.assertEqual(doc["asked"], 300)
        self.assertTrue(doc["missing"] and all(m["ask"].startswith("Record about") for m in doc["missing"]))
        self.assertEqual(used_twice(doc), [])
        self.assertEqual({c["speed"] for c in trailer.apply(s, doc)["clips"]}, {1})

    def test_short_trailers_still_come_from_the_trailer_planner(self):
        for brief in ({}, dict(recipe="island_trailer")):
            doc = trailer.plan(footage(), brief, 90)
            self.assertNotIn("story", doc)
            self.assertEqual(doc["target"], 90)
        self.assertEqual(trailer.plan(footage(), dict(recipe="gameplay_evidence"), 30)["kind"], "gameplay_video")

    def test_a_long_discover_cut_stays_clean(self):
        doc = trailer.plan(footage(), dict(title="Sky", style=dict(type="discover")), 120, seed=1)
        out = trailer.apply(footage(), doc)
        self.assertFalse([c for c in out["clips"] if c.get("kind") == "text"])
        self.assertAlmostEqual(tl.duration(out), 120, delta=2)

    def test_leaving_a_shot_out_makes_the_part_shorter(self):
        s = footage()
        doc = trailer.plan(s, dict(recipe="youtube"), 300, seed=1)
        part = next(q for q in doc["sections"] if q.get("chapter"))
        gone = part["shots"][1]
        gone["use"] = False
        length = part["length"]
        again = trailer.plan(s, doc["brief"], doc["target"], 1, None, doc)
        new = next(q for q in again["sections"] if q["id"] == part["id"])
        self.assertAlmostEqual(new["length"], length - (gone["out"] - gone["in"]), places=2)
        self.assertEqual(len(new["shots"]), len(part["shots"]))

    def test_three_openings_change_only_the_hook(self):
        for brief, target in ((dict(recipe="youtube"), 300), (dict(title="Sky"), 24)):
            doc = trailer.plan(footage(), brief, target, seed=1)
            self.assertEqual({o["id"] for o in doc["openings"]}, {"action", "reveal", "payoff"})
            first = {(o["shots"][0]["media_id"], o["shots"][0]["in"]) for o in doc["openings"]}
            self.assertEqual(len(first), 3)
            new = longform.use_opening(doc, "reveal")
            self.assertEqual(new["sections"][1:], doc["sections"][1:])
            self.assertNotEqual(new["sections"][0]["shots"], doc["sections"][0]["shots"])
            built = trailer.plan(footage(), new["brief"], new["target"], 1, None, new)
            self.assertEqual(built["sections"][0]["shots"][0]["in"], new["sections"][0]["shots"][0]["in"])
            self.assertEqual(built["sections"][0]["opening"], "reveal")
            with self.assertRaises(ValueError):
                longform.use_opening(doc, "other")


class OwnCheck(unittest.TestCase):
    def broken(self):
        s = footage()
        out = trailer.apply(s, trailer.plan(s, dict(recipe="montage", title="Sky", music_media_id="music"), 60, seed=1))
        video = [c for c in out["clips"] if c.get("mediaId") in ("a", "b")]
        twin = dict(copy.deepcopy(video[3]), id="twin", start=tl.duration(out))
        out["clips"].append(twin)
        title = next(c for c in out["clips"] if c.get("kind") == "text")
        title.update(text="This headline is much too long to be read in the time it gets", out=.5)
        return out

    def test_problems_have_times_and_fixes_that_work(self):
        state = self.broken()
        report, tries = review.review(state)
        codes = {p["code"] for p in report["problems"]}
        self.assertTrue({"repeat", "fast_text"} <= codes, codes)
        self.assertTrue(all(re.fullmatch(r"\d\d:\d\d\.\d", p["time"]) for p in report["problems"]))
        for fix in report["fixes"]:
            state = tl.reduce(state, fix["action"], fix["payload"], dict(snap=False))["state"]
        left, _ = review.review(state, None, tries)
        self.assertEqual(left["fixes"], [], left["problems"])

    def test_a_problem_gets_two_tries_then_goes_to_the_person(self):
        state, tries = self.broken(), {}
        for expected in (1, 2):
            report, tries = review.review(state, None, tries)
            self.assertEqual(next(p for p in report["problems"] if p["code"] == "repeat")["try"], expected)
        report, tries = review.review(state, None, tries)
        self.assertEqual(report["fixes"], [])
        self.assertTrue(any("already shown" in line for line in report["for_person"]))
        self.assertEqual(max(tries.values()), 2)

    def test_a_locked_track_is_never_changed(self):
        state = self.broken()
        for l in state["lanes"]:
            l["lock"] = True
        report, _ = review.review(state)
        self.assertEqual(report["fixes"], [])
        self.assertTrue(report["for_person"])

    def test_gaps_voice_and_sound_after_the_end(self):
        s = footage()
        s["media"].append(dict(id="vo", name="vo.wav", kind="audio", duration=5., vo=dict(text="Hi")))
        clip = lambda ident, media, track, start, a, b, **kw: dict(copy.deepcopy(tl.CLIP0), id=ident, mediaId=media, track=track, start=start, out=b, **{"in": a}, **kw)
        main = tl.main_id(s)
        s["lanes"] = s["lanes"] + [dict(id="v", vo=True), dict(id="m")]
        s["clips"] = [clip("1", "a", main, 0, 100, 105), clip("2", "b", main, 7, 100, 105), clip("3", "vo", "v", 1, 0, 5), clip("4", "music", "m", 0, 0, 30)]
        report, _ = review.review(s)
        self.assertEqual({p["code"] for p in report["problems"]}, {"gap", "loud_music", "long_sound"})
        for fix in report["fixes"]:
            s = tl.reduce(s, fix["action"], fix["payload"], dict(snap=False))["state"]
        self.assertNotIn("gap", {p["code"] for p in review.find(s)})
        self.assertNotIn("loud_music", {p["code"] for p in review.find(s)})


class StoryTools(unittest.TestCase):
    def setUp(self):
        self.core = Core()
        self.scope = {}
        api = types.SimpleNamespace(data=types.SimpleNamespace(scope=lambda: self.scope))
        self.tools = transact.build(api, self.core, {})

    def test_every_tool_says_what_it_does_and_has_typed_defaults(self):
        for name, fn in self.tools.items():
            self.assertTrue(name.startswith("imk_") and fn.__name__ == name and fn.__doc__)
            self.assertEqual(len(fn.__defaults__ or ()), fn.__code__.co_argcount, name)

    def test_the_brief_is_kept_changed_and_checked(self):
        put = self.tools["imk_brief_set"]
        self.assertTrue(put("p1", dict(goal="Show the race", audience="New players", duration=300, recipe="youtube", avoid=["No memes"], sources=["v1"]))["ok"])
        self.assertEqual(put("p1", dict(audience=""))["item"].get("audience"), None)
        got = self.tools["imk_brief_get"]("p1")
        self.assertEqual((got["item"]["goal"], got["revision"], [f["media_id"] for f in got["footage"]]), ("Show the race", 4, ["v1"]))
        for bad in (dict(duration=2), dict(recipe="nope"), dict(sources=["gone"]), dict(colour="red"), dict(aspect="3:1")):
            self.assertFalse(put("p1", bad)["ok"], bad)
        self.assertEqual(self.tools["imk_brief_get"]("p1")["item"]["duration"], 300)
        self.scope["readOnly"] = True
        self.assertFalse(put("p1", dict(goal="x"))["ok"])

    def test_recipes_openings_and_check(self):
        self.assertEqual(len(self.tools["imk_recipe_list"]()["items"]), 15)
        self.assertIn("two-line captions", self.tools["imk_recipe_list"]("podcast")["items"][0]["short"])
        self.assertFalse(self.tools["imk_recipe_list"]("nope")["ok"])
        self.assertFalse(self.tools["imk_plan_opening"]({}, "reveal")["ok"])
        r = self.tools["imk_video_check"]("p1")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["item"]["problems"][0]["code"], "empty")
        self.assertFalse(self.tools["imk_video_check"]("p2")["ok"])

    def test_the_agent_task_uses_only_tools_that_exist(self):
        task = agents.make_video_task(PROJECT, dict(recipe="youtube", target=300, goal="Show the race", avoid=["No memes"], chapters=["Map", "Race"], media_ids=["v1"]), "Sky")
        for needle in ("300 seconds", "Show the race", "Never do: No memes", "Map; Race", "imk_plan_opening", "imk_video_check", "two tries", "plan.missing", "new_sequence=true"):
            self.assertIn(needle, task)
        self.assertNotIn("Discover needs 15 to 30", task)
        known = set(re.findall(r'"(imk_[a-z_]+)"', (Path(__file__).resolve().parents[2] / "backend/automation/registrations.py").read_text(encoding="utf-8"))) | set(self.tools)
        self.assertEqual(set(re.findall(r"imk_[a-z_]+[a-z]", task)) - known, set())

    def test_the_wizard_offers_the_same_recipes(self):
        code = (Path(__file__).resolve().parents[2] / "ui/wizard.js").read_text(encoding="utf-8")
        rows = re.findall(r"\['(\w+)','([^']+)',(\d+)\]", code.split("const RECIPES=")[1].split(";\n")[0])
        here = [(i, r["name"], str(r["seconds"])) for i, r in recipes.RECIPES.items() if i not in (recipes.SHORT_TRAILER, recipes.ONE_TAKE)]
        self.assertEqual(rows, here)


class SkillPages(unittest.TestCase):
    def test_every_feature_tool_is_written_down_and_no_page_names_one_that_is_gone(self):
        root = Path(__file__).resolve().parents[2]
        skill = root / "skills/island-media-kit"
        head = (skill / "SKILL.md").read_text(encoding="utf-8")
        pages = {p.stem: p.read_text(encoding="utf-8") for p in (skill / "references").glob("*.md")}
        for name in pages:
            self.assertIn("| `%s` |" % name, head)
        features = importlib.import_module("agent_checks.features")
        code = {p: p.read_text(encoding="utf-8") for p in (root / "backend").rglob("*.py")}
        made = lambda lane: {n for p, text in code.items() if p.relative_to(root / "backend").parts[0] == lane and not p.name.startswith("test_")
                             for n in re.findall(r"def (imk_\w+)\(", text)}
        words = head + "".join(pages.values())
        missing = {lane: sorted(n for n in made(lane) if not re.search(r"\b%s\b" % n, words)) for lane in features.LANES + ("stream",)}
        missing["record"] = [n for n in ("imk_record_start", "imk_record_stop", "imk_record_list", "imk_record_save_replay", "imk_record_library",
                                         "imk_record_recover", "imk_record_settings") if n not in words]
        self.assertEqual({k: v for k, v in missing.items() if v}, {})
        everything = "".join(code.values())
        gone = {n for text in pages.values() for n in re.findall(r"\bimk_\w*[a-z]\b", text) if not n.startswith("imk_timeline_") and not re.search(r"\b%s\b" % n, everything)}
        self.assertEqual(gone, set())

    def test_the_calls_on_the_pages_name_only_arguments_the_tools_take(self):
        root, takes = Path(__file__).resolve().parents[2], {}
        for path in (root / "backend").rglob("*.py"):
            if not path.name.startswith("test_"):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
                    if isinstance(node, ast.FunctionDef) and node.name.startswith("imk_"):
                        takes.setdefault(node.name, set()).update(a.arg for a in node.args.args + node.args.kwonlyargs)
        calls, wrong = 0, []
        for page in (root / "skills/island-media-kit").rglob("*.md"):
            text = page.read_text(encoding="utf-8")
            for found in re.finditer(r"\b(imk_\w+)\(", text):
                depth, at, inside = 1, found.end(), ""
                while depth and at < len(text):
                    depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(text[at], 0)
                    inside += text[at] if depth == 1 else ""
                    at += 1
                inside, calls = re.sub(r'"[^"]*"', "", inside), calls + 1
                named = set(re.findall(r"\b([a-z]\w*)\s*=", inside)) | {p.strip() for p in inside.split(",") if re.fullmatch(r"[a-z]\w*", p.strip())}
                wrong += ["%s: %s(%s)" % (page.stem, found[1], n) for n in sorted(named - takes.get(found[1], set()))]
        self.assertGreater(calls, 100)
        self.assertEqual(wrong, [])


class GatewayReason(unittest.TestCase):
    def test_the_providers_reason_and_a_next_step(self):
        msg = gateway.gateway_failure({"ok": False, "error": "images API 403"}, "gpt-image-1")
        self.assertIn("images API 403", msg)
        self.assertIn("dall-e-3", msg)
        self.assertIn("Settings", gateway.gateway_failure({"ok": False, "error": "images API 401"}))


if __name__ == "__main__":
    unittest.main()
