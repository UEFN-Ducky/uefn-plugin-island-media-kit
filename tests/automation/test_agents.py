"""AI jobs from the panel run as a Ducky agent chat: the task says exactly what to do with which tools,
the chat gets the picked model or agent, starts, and is shown; the image gateway explains failures."""
import importlib
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("agent_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["agent_checks"] = pkg
agents = importlib.import_module("agent_checks.automation.agents")
gateway = importlib.import_module("agent_checks.gateway")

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


class GatewayReason(unittest.TestCase):
    def test_the_providers_reason_and_a_next_step(self):
        msg = gateway.gateway_failure({"ok": False, "error": "images API 403"}, "gpt-image-1")
        self.assertIn("images API 403", msg)
        self.assertIn("dall-e-3", msg)
        self.assertIn("Settings", gateway.gateway_failure({"ok": False, "error": "images API 401"}))


if __name__ == "__main__":
    unittest.main()
