"""A feature adds its tool, clip field and export filter without touching a shared file."""
import copy
import json
import re
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if "imk_runtime" not in sys.modules:
    package = types.ModuleType("imk_runtime")
    package.__path__ = [str(ROOT / "backend")]
    sys.modules["imk_runtime"] = package
from imk_runtime import features
from imk_runtime.edit import fields, timeline
from imk_runtime.media import export_audio
from imk_runtime.render import graph as graphmod, hooks, readiness


class Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        features.modules()  # a feature adds its fields once, when it is first imported: before tearDown puts back what was there

    def setUp(self):
        self.keep = {k: list(v) for k, v in hooks._layers.items()}, list(hooks._overlays), {k: list(v) for k, v in hooks._audio.items()}, list(hooks._clocks), copy.copy(fields.TABLES["clip"])
        self.prepares, self.sizes, self.last = list(hooks._prepares), list(hooks._sizes), set(hooks._last)

    def tearDown(self):
        layers, overlays, audio, clocks, clip = self.keep
        for k in layers:
            hooks._layers[k][:] = layers[k]
        hooks._overlays[:] = overlays
        for k in audio:
            hooks._audio[k][:] = audio[k]
        hooks._clocks[:] = clocks
        hooks._prepares[:], hooks._sizes[:] = self.prepares, self.sizes
        hooks._last.clear()
        hooks._last.update(self.last)
        fields.TABLES["clip"].clear()
        fields.TABLES["clip"].update(clip)

    def compile(self, **patch):
        request = json.loads((ROOT / "tests/assets/fixtures/remaining-segment-job-geometry.json").read_text())["job"]["request"]
        next(c for c in request["sequence"]["clips"] if c["id"] == "proof-29").update(dict(rot=0), **patch)
        return graphmod.compile_graph(request, {m["id"]: "verified-original.png" for m in request["media"]})

    def test_a_lane_registers_itself(self):
        def imk_demo_ping(name: str = "") -> dict:
            """Answer."""
            return dict(ok=True, name=name)

        def imk_demo_quiet() -> dict:
            """Panel only."""
            return dict(ok=True)
        imk_demo_quiet.panel_only = True
        tools, rpcs, nodes, logs = {}, {}, {}, []
        api = SimpleNamespace(log=logs.append, register_panel_rpc=rpcs.__setitem__, tool=lambda name, listener: lambda fn: tools.setdefault(name, fn),
                              register_pipeline_node=lambda name: lambda fn: nodes.setdefault(name, fn))
        lane = SimpleNamespace(build=lambda api, core, actions: dict(imk_demo_ping=imk_demo_ping, imk_demo_quiet=imk_demo_quiet))
        broken = SimpleNamespace(build=lambda *a: 1 / 0)
        original, actions = features.modules, {}
        features.modules = lambda log=None: [("broken", broken), ("demo", lane)]
        try:
            added = features.install(api, None, actions, lambda fn: fn)
        finally:
            features.modules = original
        self.assertEqual(added, ["imk_demo_ping", "imk_demo_quiet"])
        self.assertEqual((set(tools), set(rpcs), set(nodes), set(actions)), ({"imk_demo_ping"}, set(added), {"island-media-kit.imk_demo_ping"}, {"imk_demo_ping"}))
        self.assertIn("broken is off", logs[0])

    def test_every_lane_is_there(self):
        self.assertEqual([name for name, _ in features.modules()], list(features.LANES))

    def test_the_unedited_take_check_knows_every_clip_field(self):
        """A new field goes in readiness.RETOUCHES when it changes the picture, or here when it does not."""
        fresh = types.ModuleType("imk_all_fields")  # the other tests here put back the fields they found
        fresh.__path__ = [str(ROOT / "backend")]
        sys.modules["imk_all_fields"] = fresh
        features.importlib.import_module("imk_all_fields.features").modules()
        silent = {"mixer", "text", "edit", "transitions"}  # sound, titles, what belongs together; a transition's settings need a transition
        rows = {name for name, (owner, _) in sys.modules["imk_all_fields.edit.fields"].TABLES["clip"].items() if owner not in silent}
        self.assertEqual(rows - {"ax", "ay", "sampling", "keep"}, set(readiness.RETOUCHES))

    def test_a_lane_that_does_not_import_leaves_the_rest_on(self):
        real, logs = features.importlib.import_module, []

        def load(name, package=None):
            if name == ".speech":
                raise SyntaxError("half written")
            if name == ".audio":
                raise ModuleNotFoundError("No module named 'numpy'", name="numpy")
            return real(name, package)
        features.importlib = SimpleNamespace(import_module=load)
        try:
            names = [name for name, _ in features.modules(logs.append)]
            with self.assertRaises(ModuleNotFoundError):
                features.modules()
        finally:
            features.importlib = sys.modules["importlib"]
        self.assertIn("edit.migrate", names)
        self.assertEqual(sorted(line.split(" is off")[0] for line in logs), ["Feature audio", "Feature speech"])

    def test_a_field_is_checked_and_its_default_not_stored(self):
        fields.register("demo", clip=dict(gleam=fields.Field(0, 0, 5)))
        state = dict(lanes=[dict(id="V1", main=True)], media=[], clips=[dict(id="a", track="V1", start=0, speed=1, **{"in": 0, "out": 2})])
        timeline.clip_patch(state, "a", dict(gleam=3, x=4))
        self.assertEqual((state["clips"][0]["gleam"], state["clips"][0]["x"]), (3, 4))
        with self.assertRaisesRegex(ValueError, "goes from 0 to 5"):
            timeline.clip_patch(state, "a", dict(gleam=9))
        timeline.clip_patch(state, "a", dict(gleam=0))
        self.assertNotIn("gleam", state["clips"][0])
        with self.assertRaisesRegex(ValueError, "belongs to demo"):
            fields.register("other", clip=dict(gleam=fields.Field(1)))
        with self.assertRaises(ValueError):
            fields.register("demo", clip=dict(speed=fields.Field(1)))

    def test_layer_hooks_run_at_their_stage_and_change_nothing_else(self):
        plain = self.compile()["filter_complex"]

        def crop(clip, ctx):
            return ["crop=iw/2:ih"]

        def split(clip, ctx):
            mask = ctx.input("mask.png")
            return [lambda graph, src, dst: graph.append("[" + src + "]" + mask + "alphamerge[" + dst + "]")]
        hooks.layer("source", crop, match=lambda c: c.get("demo"))
        hooks.layer("placed", split, match=lambda c: c.get("demo"))
        self.assertEqual(self.compile()["filter_complex"], plain, "a clip without the field exports as before")
        got = self.compile(demo=1)
        text = got["filter_complex"]
        self.assertLess(text.index("crop=iw/2:ih"), text.index("scale=", text.index("crop=iw/2:ih")))
        self.assertIn("alphamerge", text)
        self.assertIn("mask.png", got["input_arguments"])

    def test_a_source_filter_can_hand_on_a_larger_picture(self):
        plain = self.compile()["filter_complex"]

        def frame(clip, ctx):
            return ["pad=2*iw:ih:iw/2:0"]

        def key(clip, ctx):
            return ["colorkey=lime"]
        hooks.layer("source", frame, match=lambda c: c.get("demo"), last=True)
        hooks.layer("source", key, match=lambda c: c.get("demo"))
        hooks.size(lambda clip, w, h: (2 * w, h, 2., 1.), match=lambda c: c.get("demo"))
        self.assertEqual(self.compile()["filter_complex"], plain, "a clip without the field exports as before")
        text = self.compile(demo=1)["filter_complex"]
        self.assertLess(text.index("colorkey=lime"), text.index("pad=2*iw"), "the shape comes after the keying")
        width, height = map(int, re.search(r"colorkey=lime,pad=2\*iw:ih:iw/2:0,scale=(\d+):(\d+)", text).groups())
        self.assertIn("scale=%d:%d:" % (width // 2, height), plain, "twice the area, the clip itself as large as before")

    def test_a_request_is_prepared_in_order_before_it_is_drawn(self):
        seen = []

        def late(request):
            seen.append("late")
            return request

        def early(request):
            seen.append("early")
            return dict(request, sequence=dict(request["sequence"], clips=[dict(c, x=40) if c["id"] == "proof-29" else c for c in request["sequence"]["clips"]]))
        plain, moved = self.compile()["filter_complex"], self.compile(x=40)["filter_complex"]
        self.assertNotEqual(plain, moved)
        hooks.prepare(late)
        self.assertEqual(self.compile()["filter_complex"], plain)
        seen.clear()
        hooks.prepare(early, order=10)
        self.assertEqual((self.compile()["filter_complex"], seen), (moved, ["early", "late"]))

    def test_another_clock(self):
        def frozen(c):
            return bool(c.get("demo_hold"))
        hooks.timing(frozen, length=lambda c: c["demo_hold"], source=lambda c, p: c["in"], audio=lambda c, ctx: ["volume=0"])
        clip = {"id": "a", "mediaId": "m", "track": "V", "start": 0, "in": 1, "out": 2, "speed": 1, "demo_hold": 5}
        self.assertEqual((hooks.clip_length(clip), hooks.source_at(clip, 3)), (5, 1))
        request = dict(range=dict(start=0), media=[dict(id="m", kind="video", has_audio=True)], sequence=dict(lanes=[dict(id="V")], clips=[clip]))
        plan = export_audio.compile_audio(request, {"m": 0}, 48000 * 5, 5)
        self.assertEqual(plan["clips"][0]["end_sample"], 48000 * 5)
        self.assertIn("volume=0", ";".join(plan["graph"]))


if __name__ == "__main__":
    unittest.main()
