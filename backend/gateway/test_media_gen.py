"""Gateway video/music: listing from a fake host registry, paid-call confirm, media library add, keyless hidden."""
import asyncio
import importlib
from pathlib import Path
import sys
import tempfile
import types
import unittest

pkg = types.ModuleType("gateway_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules["gateway_checks"] = pkg
gateway = importlib.import_module("gateway_checks.gateway")
media_gen = importlib.import_module("gateway_checks.gateway.media_gen")

MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 64


class FakeHost:
    """media_generators(kind) like core: only rows whose secret_key is saved."""

    def __init__(self):
        self.rows, self.keys, self.calls = [], {}, []

    def add(self, pid, kind, fn, **describe):
        self.rows.append(dict(plugin_id=pid, kind=kind, fn=fn, **describe))

    def media_generators(self, kind):
        return [r for r in self.rows if r["kind"] == kind and (not r.get("secret_key") or self.keys.get(r["secret_key"]))]


class FakeCore:
    def __init__(self):
        self.project, self.events = dict(id="p1", revision=1), []

    def safe_id(self, value):
        return str(value)

    def get_project(self, pid):
        return self.project if pid == "p1" else None

    def emit(self, name, payload):
        self.events.append((name, payload))


def fake_media_actions(log):
    def rec(name, **extra):
        def fn(**kw):
            log.append((name, kw))
            return dict(ok=True, **extra)
        return fn
    return dict(imk_asset_begin=rec("begin", item=dict(id="a1")), imk_asset_putchunk=rec("chunk"),
                imk_asset_commit=rec("commit"), imk_media_put=rec("put"), imk_media_probe=rec("probe"))


class FakeData:
    def scope(self):
        return {}


class VideoAndMusicGateways(unittest.TestCase):
    def setUp(self):
        self.host, self.core, self.log = FakeHost(), FakeCore(), []
        self.orig_registry, self.orig_media = media_gen._registry, gateway.media
        media_gen._registry = self.host.media_generators
        gateway.media = types.SimpleNamespace(build=lambda api, core: fake_media_actions(self.log))
        self.tools = gateway.build(types.SimpleNamespace(data=FakeData()), self.core)

    def tearDown(self):
        media_gen._registry, gateway.media = self.orig_registry, self.orig_media

    def video(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "clip.mp4"
        path.write_bytes(MP4)

        def make(prompt, **options):
            self.host.calls.append((prompt, options))
            return dict(path=str(path), mime="video/mp4")
        return make

    def gen(self, **kw):
        return asyncio.run(self.tools["imk_gateway_generate"](project_id="p1", prompt="a duck surfing", **kw))

    def test_lists_video_and_music_providers_and_hides_keyless(self):
        self.host.add("higgsfield", "video", self.video(), label="Higgsfield", secret_key="higgsfield")
        self.host.add("freebeats", "music", lambda p, **o: {}, label="Free beats", paid=False)
        self.assertEqual(media_gen.listing()["video_gateways"], [])  # no saved key: hidden
        self.host.keys["higgsfield"] = "k"
        rows = media_gen.listing()
        self.assertEqual([r["id"] for r in rows["video_gateways"]], ["higgsfield"])
        self.assertEqual(rows["music_gateways"][0]["paid"], False)
        self.assertNotIn("fn", rows["video_gateways"][0])

    def test_paid_video_refuses_without_confirm_then_adds_media(self):
        self.host.add("higgsfield", "video", self.video(), label="Higgsfield", secret_key="higgsfield", cost="~1.5 credits")
        self.host.keys["higgsfield"] = "k"
        asked = self.gen(kind="video", duration=5)
        self.assertEqual((asked["ok"], asked["needs_confirm"], asked["cost"]), (False, True, "~1.5 credits"))
        self.assertEqual(self.host.calls, [])  # nothing made, nothing spent
        made = self.gen(kind="video", duration=5, confirm=True)
        self.assertTrue(made["ok"], made)
        self.assertEqual(self.host.calls, [("a duck surfing", dict(duration=5, confirm_spend=True))])
        put = next(kw for name, kw in self.log if name == "put")
        self.assertEqual((put["media_id"], put["fields"]["asset_ref"], put["fields"]["kind"]), (made["media_id"], "a1", "video"))
        self.assertEqual([n for n, _ in self.log], ["begin", "chunk", "commit", "put", "probe"])
        self.assertEqual(self.core.events[-1][1]["media_id"], made["media_id"])

    def test_estimate_callable_is_the_cost(self):
        self.host.add("pricey", "music", lambda p, **o: {}, estimate=lambda p, **o: dict(usd=0.25))
        self.assertEqual(self.gen(kind="music")["cost"], dict(usd=0.25))

    def test_keyless_provider_cannot_be_used_and_bad_results_fail(self):
        self.host.add("higgsfield", "video", self.video(), secret_key="higgsfield")
        out = self.gen(kind="video", gateway_id="higgsfield", confirm=True)
        self.assertEqual(out["code"], "gateway_unavailable")
        self.host.add("wrong", "music", lambda p, **o: dict(b64="AAAA", mime="video/mp4"), paid=False)
        self.assertIn("not music", self.gen(kind="music")["error"])
        self.assertEqual(self.gen(kind="sound")["code"], "unsupported_kind")


if __name__ == "__main__":
    unittest.main()
