"""Studio wiring: registered tools, music on the timeline, panel frame bridge, limits before jobs."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[1])]
import backend
import working_ffmpeg
from backend import studio
from backend.contracts.acceptance import MemoryData

NEW = ("imk_limits_get", "imk_motion_generate", "imk_motion_place", "imk_motion_frame_claim", "imk_music_generate",
       "imk_sfx_generate", "imk_voice_script", "imk_record_start", "imk_stream_start", "imk_stream_status",
       "imk_timeline_batch")


def use_ffmpeg(test):
    """Outside the app imk_motion_render starts the FFmpeg on PATH: put one there that starts, and a folder for its films."""
    if not working_ffmpeg.find():
        test.skipTest("No FFmpeg on this PC starts (the app supplies its managed copy)")
    patch = mock.patch.dict(os.environ, PATH=working_ffmpeg.path_with_it())
    patch.start()
    test.addCleanup(patch.stop)
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    return Path(folder.name)


def registered(prefs=None, visible=False):
    tools, rpc, nodes = {}, {}, {}

    class API:
        plugin_id = "island-media-kit"

        def __init__(self):
            self.data = MemoryData()
            self.changeset = SimpleNamespace(record=lambda **kw: None)

        def tool(self, fn=None, **kw):
            def keep(f):
                tools[kw.get("name", f.__name__)] = f
                return f
            return keep(fn) if fn else keep

        def register_panel_rpc(self, name, fn):
            rpc[name] = fn

        def register_pipeline_node(self, name):
            return lambda fn: nodes.setdefault(name, fn)

        def panel_state(self):
            return dict(open=visible, visible=visible)

        def local_dir(self, name=""):
            folder = Path(LOCAL.name) / name
            folder.mkdir(parents=True, exist_ok=True)
            return folder

        def log(self, message):
            if " is off: " in message:  # a feature that can't start only says so in the log
                raise AssertionError(message)

    api = API()
    PREFS[id(api)] = prefs or {}
    backend.register(api, agent_jobs=False)
    return tools, rpc, nodes


PREFS, LOCAL = {}, tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
# Settings come from the host app; here each registered API gets its own.
backend.limits._prefs = lambda api: PREFS.get(id(api), {})


class Registration(unittest.TestCase):
    def test_new_tools_are_mcp_rpc_and_nodes(self):
        tools, rpc, nodes = registered()
        for name in NEW:
            self.assertIn(name, tools)
            self.assertIs(getattr(tools[name], "__wrapped__", tools[name]), rpc[name])  # agents get a compacting wrapper
            self.assertIn("island-media-kit." + name, nodes)

    def test_plugin_json_lists_every_workflow_node(self):
        _, _, nodes = registered()
        plugin = json.loads((Path(__file__).resolve().parents[2] / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual({n["id"] for n in plugin["contributes"]["automations"]["nodes"]}, set(nodes))

    def test_the_self_test_passes_and_leaves_the_running_kit_alone(self):
        tools, _, _ = registered()
        from backend import publish
        from backend.edit import export_fonts
        from backend.media import linked
        running = lambda: (list(publish._LIVE), export_fonts.local_font, linked._LOCAL_DIR[0])  # noqa: E731
        before = running()
        result = tools["imk_selftest"]()
        self.assertTrue(result["ok"], {k: v for k, v in result.items() if isinstance(v, dict) and not v.get("ok", True)})
        self.assertGreater(result["features"]["actions"], 100)
        self.assertEqual(running(), before)

    def test_retime_answers_a_bad_project_id(self):
        tools, _, _ = registered()
        self.assertEqual(tools["imk_clip_retime"](project_id="", clip_id="c", reverse=True)["code"], "invalid_input")

    def test_a_package_can_add_arguments_and_actions(self):
        """No list to edit: a new argument reaches the tool, a new action is a tool, a panel-only one is a panel call."""
        import inspect
        build = backend.capture.build

        def levels():
            return dict(ok=True)
        levels.panel_only = True

        def changed(api, core):
            made = build(api, core)

            def start(mode="record", target="screen", title="", fps=30, audio="auto", max_seconds=3600,
                      replay_seconds=30, label="", crew=""):
                return dict(ok=True, crew=crew)

            def library(state=""):
                """List the takes."""
                return dict(ok=True, state=state)
            return dict(made, imk_record_start=start, imk_record_shelf=library, imk_record_meter=levels)
        backend.capture.build = changed
        try:
            tools, rpc, nodes = registered()
        finally:
            backend.capture.build = build
        self.assertEqual(rpc["imk_record_start"](crew="B")["crew"], "B")
        self.assertIn("crew", inspect.signature(tools["imk_record_start"]).parameters)
        self.assertIn("Start recording", tools["imk_record_start"].__doc__)
        self.assertEqual(tools["imk_record_shelf"](state="kept")["state"], "kept")
        self.assertIn("island-media-kit.imk_record_shelf", nodes)
        self.assertIn("imk_record_meter", rpc)
        self.assertNotIn("imk_record_meter", tools)

    def test_voices_is_the_music_one(self):
        tools, _, _ = registered()
        from backend.music import voices
        original = voices.list_all_voices
        voices.list_all_voices = lambda: [dict(id="plugin:elevenlabs:", label="ElevenLabs")]
        try:
            self.assertEqual(tools["imk_voices"]()["voices"][0]["id"], "plugin:elevenlabs:")
        finally:
            voices.list_all_voices = original


class MusicOnTimeline(unittest.TestCase):
    def test_music_lands_on_an_audio_track(self):
        tools, _, _ = registered()
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        made = tools["imk_music_generate"](project_id=pid, style="edm", bpm=120, bars=2, at=0)
        self.assertTrue(made.get("ok"), made)
        self.assertTrue(made.get("placed"), made)
        line = tools["imk_timeline_get"](project_id=pid)
        clips = line["item"]["clips"]
        self.assertTrue(any(c.get("mediaId") == made["item"]["id"] for c in clips), line["item"].keys())


class Batch(unittest.TestCase):
    def test_steps_reference_earlier_clips_and_lanes(self):
        tools, _, _ = registered()
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        done = tools["imk_timeline_batch"](project_id=pid, steps=[
            dict(action="place_text", payload=dict(preset_id="title", time=0, track="__top")),
            dict(action="clip_patch", payload=dict(clip_id="$0", patch=dict(text="UEFN Ducky", out=4))),
            dict(action="place_text", payload=dict(preset_id="sub", time=5, track="$0.track")),
        ])
        self.assertTrue(done["ok"], done)
        self.assertEqual([len(m) for m in done["made"]], [1, 0, 1])
        self.assertNotIn("item", done)  # compact: no whole project in the reply
        clips = {c["id"]: c for c in tools["imk_timeline_get"](project_id=pid)["item"]["clips"]}
        first, second = clips[done["made"][0][0]], clips[done["made"][2][0]]
        self.assertEqual((first["text"], first["out"]), ("UEFN Ducky", 4))
        self.assertEqual(first["track"], second["track"])

    def test_failing_step_stops_and_says_which(self):
        tools, _, _ = registered()
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        done = tools["imk_timeline_batch"](project_id=pid, steps=[
            dict(action="place_text", payload=dict(preset_id="title", time=0)),
            dict(action="place_media", payload=dict(media_id="missing", time=0)),
            dict(action="place_text", payload=dict(preset_id="sub", time=1)),
        ])
        self.assertFalse(done["ok"])
        self.assertEqual(done["failed"]["step"], 1)
        self.assertEqual(len(done["made"]), 1)
        self.assertFalse(tools["imk_timeline_batch"](project_id=pid, steps=[])["ok"])


class Frames(unittest.TestCase):
    def test_panel_draws_each_frame_once(self):
        bridge = studio.FrameBridge(wait=60)
        stop = threading.Event()

        def panel():
            while not stop.is_set():
                job = bridge.claim()["job"]
                if job:
                    pixel = bytes([job["index"] % 256, 0, 0, 255])
                    self.assertTrue(bridge.put(job["id"], base64.b64encode(pixel * job["w"] * job["h"]).decode())["ok"])
        worker = threading.Thread(target=panel, daemon=True)
        worker.start()
        try:
            got = [bridge.rasterize("<canvas>", i / 30, i, (4, 2)) for i in range(150)]
        finally:
            stop.set()
            worker.join(2)
        self.assertEqual(len(got), 150)
        self.assertTrue(all(len(f) == 4 * 2 * 4 for f in got))
        self.assertEqual(got[149][0], 149)

    def test_prepared_render_claims_batches_of_png(self):
        import struct
        import zlib

        def chunk(kind, body):
            return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 2, 8, 6, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(b"\x00" + b"\x01\x02\x03\xff" * 4 + b"\x00" + b"\x01\x02\x03\xff" * 4)) + chunk(b"IEND", b""))
        bridge = studio.FrameBridge(wait=60)
        times = [i / 30 for i in range(150)]
        bridge.prepare("<canvas>", times, (4, 2))
        claims, stop = [], threading.Event()

        def panel():
            while not stop.is_set():
                job = bridge.claim()["job"]
                if job and (not claims or claims[-1] != job["id"]):
                    claims.append(job["id"])
                    for f in job["frames"]:
                        self.assertTrue(bridge.put(f["id"], base64.b64encode(png).decode())["ok"])
        worker = threading.Thread(target=panel, daemon=True)
        worker.start()
        try:
            got = [bridge.rasterize("<canvas>", t, i, (4, 2)) for i, t in enumerate(times)]
        finally:
            stop.set()
            worker.join(2)
        self.assertEqual(len(got), 150)
        self.assertTrue(all(f == png for f in got))
        self.assertEqual(len(claims), 150 // studio.BATCH)
        bad = studio.FrameBridge(wait=.2)
        bad.prepare("<canvas>", times, (8, 8))
        threading.Thread(target=lambda: (time.sleep(.05), bad.put(bad.claim()["job"]["frames"][0]["id"],
                                                                  base64.b64encode(png).decode())), daemon=True).start()
        with self.assertRaises(RuntimeError):  # a 4x2 PNG is refused for an 8x8 render; the frame never arrives
            bad.rasterize("<canvas>", 0, 0, (8, 8))

    def test_wrong_size_and_stale_job_refused(self):
        bridge = studio.FrameBridge(wait=.2)
        self.assertEqual(bridge.put("nope", "")["code"], "not_found")
        with self.assertRaises(RuntimeError):
            bridge.rasterize("<canvas>", 0, 0, (2, 2))
        self.assertIsNone(bridge.claim()["job"])


class IdlePanel(unittest.TestCase):
    """A panel that counts as on screen but never picks a batch up hands the render to headless Edge
    (it used to wait FRAME_WAIT and fail with 'keep its tab open')."""

    class FakeHeadless:
        def __init__(self):
            self.prepared, self.calls = None, []

        def prepare(self, html, times, size):
            self.prepared = (html, list(times), size)

        def __call__(self, html, t, index, size):
            self.calls.append(index)
            return b"edge%d" % index

    def test_unclaimed_first_batch_goes_to_headless(self):
        bridge = studio.FrameBridge(wait=120, claim_wait=.2)
        edge = self.FakeHeadless()
        r = studio.Rasterizer(bridge, edge, lambda: True)
        times = [i / 30 for i in range(40)]
        r.prepare("<canvas>", times, (4, 2))
        started = time.monotonic()
        got = [r("<canvas>", t, i, (4, 2)) for i, t in enumerate(times)]
        self.assertLess(time.monotonic() - started, 60)  # not the wait for a frame
        self.assertEqual(got, [b"edge%d" % i for i in range(40)])
        self.assertEqual(edge.prepared, ("<canvas>", times, (4, 2)))
        self.assertIsNone(bridge.claim()["job"])  # the abandoned job is withdrawn

    def test_panel_that_drew_then_stopped_still_fails(self):
        bridge = studio.FrameBridge(wait=10, claim_wait=3)
        edge = self.FakeHeadless()
        r = studio.Rasterizer(bridge, edge, lambda: True)
        times = [i / 30 for i in range(studio.BATCH + 5)]
        r.prepare("<canvas>", times, (1, 1))
        done = threading.Event()

        def panel_one_batch():
            while not done.is_set():
                job = bridge.claim()["job"]
                if job:
                    for f in job["frames"]:
                        bridge.put(f["id"], base64.b64encode(bytes([1, 2, 3, 255])).decode())
                    return
                time.sleep(.01)
        threading.Thread(target=panel_one_batch, daemon=True).start()
        try:
            for i in range(studio.BATCH):
                self.assertEqual(len(r("<canvas>", times[i], i, (1, 1))), 4)
            with self.assertRaises(RuntimeError) as caught:
                r("<canvas>", times[studio.BATCH], studio.BATCH, (1, 1))
        finally:
            done.set()
        self.assertIn("keep its tab open", str(caught.exception))
        self.assertEqual(edge.calls, [])  # frames already drawn by the panel are never mixed with Edge's

    def test_claimed_batch_waits_for_a_slow_panel(self):
        bridge = studio.FrameBridge(wait=60, claim_wait=2)

        def slow_panel():
            while True:
                job = bridge.claim()["job"]
                if job:
                    time.sleep(2.5)  # longer than claim_wait, shorter than wait
                    bridge.put(job["frames"][0]["id"] if job.get("frames") else job["id"],
                               base64.b64encode(bytes([9, 9, 9, 255])).decode())
                    return
                time.sleep(.01)
        threading.Thread(target=slow_panel, daemon=True).start()
        self.assertEqual(bridge.rasterize("<canvas>", 0, 0, (1, 1)), bytes([9, 9, 9, 255]))


class Headless(unittest.TestCase):
    def test_batches_per_edge_run(self):
        from backend.motion.headless import HeadlessRasterizer
        runs = []

        def draw(html, times, size):
            runs.append(list(times))
            return [b"f%d" % round(t * 30) for t in times]
        r = HeadlessRasterizer(draw=draw, batch=30)
        times = [i / 30 for i in range(75)]
        r.prepare("<x>", times, (4, 2))
        got = [r("<x>", t, i, (4, 2)) for i, t in enumerate(times)]
        self.assertEqual(got[74], b"f74")
        self.assertEqual([len(x) for x in runs], [30, 30, 15])

    def test_short_runs_continue_where_they_stopped(self):
        from backend.motion.headless import HeadlessRasterizer
        runs = []

        def draw(html, times, size):  # Edge stops a batch early when its frames get big
            runs.append(len(times))
            return [b"f%d" % round(t * 30) for t in times[:7]]
        r = HeadlessRasterizer(draw=draw, batch=30)
        times = [i / 30 for i in range(40)]
        r.prepare("<x>", times, (4, 2))
        got = [r("<x>", t, i, (4, 2)) for i, t in enumerate(times)]
        self.assertEqual(got, [b"f%d" % i for i in range(40)])
        self.assertEqual(len(runs), 6)

    MOVING = ('<meta name="motion:duration" content="4"><canvas id="stage"></canvas><script>function render(t,ctx,w,h){ctx.fillStyle="rgb("+Math.round(t*60)+",40,90)";'
              'ctx.fillRect(0,0,w,h);ctx.fillStyle="#fff";ctx.beginPath();ctx.arc(20+t*20,18,9,0,7);ctx.fill();if(t>BREAKS)throw new Error("too late")}</script>')

    def crew(self, html, count, size=(120, 40)):
        from backend.motion import headless
        from backend.motion.film_crew import FilmCrew
        if not headless.available():
            self.skipTest("Microsoft Edge is not installed")
        made = []
        r = headless.HeadlessRasterizer(crew=lambda *plan: made.append(FilmCrew(*plan)) or made[-1])
        times = [i / 30 for i in range(count)]
        r.prepare(html, times, size)
        return r, times, made

    def test_several_edges_draw_the_same_pictures_in_order(self):
        from backend.motion import headless
        html = self.MOVING.replace("BREAKS", "99")
        r, times, made = self.crew(html, 110)
        got = [r(html, t, i, (120, 40)) for i, t in enumerate(times)]
        some = [0, 1, 37, 90, 109]
        self.assertEqual([got[i] for i in some], headless.draw_frames(html, [times[i] for i in some], (120, 40)))
        self.assertEqual(len(made), 1)
        self.assertGreater(made[0].workers, 1)
        self.assertTrue(made[0].over, "the Edges are closed after the last frame")
        self.assertTrue(all(e.poll() is not None for e in made[0].edges))
        self.assertFalse([f.name for f in made[0].folders if Path(f.name).exists()])

    def test_a_scene_that_breaks_half_way_says_so_and_leaves_nothing_open(self):
        from backend.motion import render
        html = self.MOVING.replace("BREAKS", "1.5")
        r, times, made = self.crew(html, 110)

        class Draw:
            prepare = staticmethod(lambda times: None)
            close = r.close
            def __call__(self, t, index): return r(html, t, index, (120, 40))
        with self.assertRaisesRegex(render.RenderError, "too late"):
            render.render_scene(dict(duration=110 / 30, size=(120, 40)), Draw(), "x.mp4", fps=30, command=[sys.executable, "-c", "import sys;sys.stdin.buffer.read()"])
        self.assertTrue(made[0].over and all(e.poll() is not None for e in made[0].edges))

    def test_a_crew_that_never_starts_leaves_it_to_the_batches(self):
        from backend.motion.headless import HeadlessRasterizer

        class Idle:
            def __init__(self, *plan): pass
            def frame(self, index): raise OSError("no door")
            def close(self): closed.append(1)
        closed = []
        r = HeadlessRasterizer(draw=lambda html, times, size: [b"f%d" % round(t * 30) for t in times], batch=10, crew=Idle)
        times = [i / 30 for i in range(25)]
        r.prepare("<x>", times, (4, 2))
        self.assertEqual([r("<x>", t, i, (4, 2)) for i, t in enumerate(times)], [b"f%d" % i for i in range(25)])
        self.assertEqual(closed, [1])

    def test_a_long_render_goes_to_edge_though_the_panel_is_open(self):
        panel, edge = IdlePanel.FakeHeadless(), IdlePanel.FakeHeadless()
        for count, installed, drawn in ((studio.LONG, True, edge), (studio.LONG - 1, True, panel), (studio.LONG, False, panel)):
            r = studio.Rasterizer(panel, edge, lambda: True, lambda: installed)
            r.prepare("<x>", [0.] * count, (4, 2))
            self.assertIs(r.use, drawn)

    def test_a_long_scene_is_placed_once_over_several_calls(self):
        from backend.motion import headless
        go, drawn = threading.Event(), []

        class Slow:
            def __init__(self, **kw): pass
            def prepare(self, html, times, size): pass
            def __call__(self, html, t, index, size):
                drawn.append(index)
                if index == 5:
                    go.wait(20)
                return bytes([index, 0, 0, 255]) * (64 * 36)
        use_ffmpeg(self)
        for name, stand_in in (("HeadlessRasterizer", Slow), ("available", lambda: True)):
            patch = mock.patch.object(headless, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        tools, _, _ = registered(visible=False)
        pid = tools["imk_project_create"](name="Film")["item"]["id"]
        sid = tools["imk_motion_generate"](project_id=pid, template="title_card", params={"duration": 1, "size": "64x36"})["scene"]["id"]
        first = tools["imk_motion_place"](project_id=pid, scene_id=sid, fps=10, transparent=True, wait_seconds=.5)
        self.assertEqual((first["ok"], first["status"], first["placed"]), (True, "running", None), first)
        self.assertIn(first["job_id"], first["message"])
        self.assertEqual(tools["imk_motion_place"](job_id=first["job_id"], wait_seconds=0)["status"], "running")
        go.set()
        done = tools["imk_motion_place"](job_id=first["job_id"], wait_seconds=60)
        self.assertTrue(done["ok"] and done["placed"], done)
        self.assertEqual(drawn, list(range(10)))
        self.assertEqual(tools["imk_motion_place"](job_id=first["job_id"])["media_id"], done["media_id"])
        self.assertEqual(len([c for c in tools["imk_project_get"](project_id=pid)["item"]["video"]["media"]]), 1)
        self.assertEqual(tools["imk_motion_place"](job_id="gone")["code"], "not_found")
        self.assertEqual(tools["imk_motion_place"](project_id=pid, scene_id=sid, wait_seconds="soon")["code"], "invalid_arguments")
        # A changed scene takes the place of its old picture: same clip, same spot, nothing else moves.
        def clips():
            return tools["imk_timeline_get"](project_id=pid)["item"]["clips"]
        old = clips()[0]
        self.assertTrue(tools["imk_motion_edit"](project_id=pid, scene_id=sid, params={"title": "New words"})["ok"])
        swapped = tools["imk_motion_place"](project_id=pid, scene_id=sid, fps=10, transparent=True, clip_id=old["id"], wait_seconds=60)
        self.assertEqual((swapped["ok"], swapped["placed"], swapped.get("replaced")), (True, True, old["id"]), swapped)
        new = clips()
        self.assertEqual([c["id"] for c in new], [old["id"]])
        self.assertEqual((new[0]["mediaId"], new[0]["start"], new[0]["track"]), (swapped["media_id"], old["start"], old["track"]))
        self.assertNotEqual(swapped["media_id"], done["media_id"])
        self.assertEqual(tools["imk_motion_place"](project_id=pid, scene_id=sid, clip_id="gone", wait_seconds=60)["code"], "not_found")

    def test_big_frames_split_across_edge_runs(self):
        from backend.motion import headless
        if not headless.available():
            self.skipTest("Microsoft Edge is not installed")
        html = ('<meta name="motion:duration" content="1"><canvas id="stage"></canvas><script>'
                'function render(t,ctx,w,h){for(let i=0;i<w;i+=2)for(let j=0;j<h;j+=2){'
                'ctx.fillStyle="rgb("+((i*7+j*13+t*99)%256|0)+","+((i*j)%256)+",90)";ctx.fillRect(i,j,2,2)}}</script>')
        frames = headless.draw_frames(html, [0, .1, .2, .3], (320, 180), max_bytes=1)
        self.assertEqual(len(frames), 1)  # stops after the first frame once over budget
        self.assertEqual(len(headless.draw_frames(html, [0, .1, .2, .3], (320, 180))), 4)

    def test_hidden_panel_renders_in_edge(self):
        from backend.motion import headless
        if not headless.available():
            self.skipTest("Microsoft Edge is not installed")
        folder = use_ffmpeg(self)
        tools, _, _ = registered(visible=False)
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        sid = tools["imk_motion_generate"](project_id=pid, template="title_card",
                                           params={"duration": 1, "size": "64x36"})["scene"]["id"]
        made = tools["imk_motion_render"](project_id=pid, scene_id=sid, fps=10,
                                          out_path=str(folder / "m.webm"))  # VP9: outside the app there is no picked H.264 encoder
        self.assertTrue(made.get("ok"), made)
        self.assertEqual(made["frames"], 10)

    def test_parallel_renders_take_turns(self):
        from backend.motion import headless
        if not headless.available():
            self.skipTest("Microsoft Edge is not installed")
        folder = use_ffmpeg(self)
        tools, _, _ = registered(visible=False)
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        sids = [tools["imk_motion_generate"](project_id=pid, template="title_card",
                                             params={"duration": 1, "size": "64x36", "title": str(i)})["scene"]["id"]
                for i in range(3)]
        got = {}

        def render(i):
            got[i] = tools["imk_motion_render"](project_id=pid, scene_id=sids[i], fps=10,
                                                out_path=str(folder / ("m%d.webm" % i)))
        workers = [threading.Thread(target=render, args=(i,)) for i in range(3)]
        for w in workers:
            w.start()
        for w in workers:
            w.join(600)
        self.assertEqual([got[i].get("frames") for i in range(3)], [10, 10, 10], got)


class Limits(unittest.TestCase):
    def test_render_without_panel_or_edge_says_so(self):
        from backend.motion import headless
        original = headless.available
        headless.available = lambda: False
        try:
            tools, _, _ = registered()
            self.assertEqual(tools["imk_motion_render"](project_id="p", scene_id="s")["code"], "no_rasterizer")
        finally:
            headless.available = original
        self.assertFalse(tools["imk_motion_place"](project_id="", scene_id="s")["ok"])

    def test_record_and_stream_checked_first(self):
        tools, _, _ = registered(prefs={"limits_record_max_s": "60", "limits_stream_max_h": "720"})
        refused = tools["imk_record_start"](max_seconds=61)
        self.assertEqual(refused["code"], "limit_exceeded")
        self.assertEqual(tools["imk_stream_start"](preset="1080p30")["code"], "limit_exceeded")
        self.assertEqual(tools["imk_limits_get"]()["limits"]["record"]["max_s"], 60)

    def test_render_limit_after_panel_check(self):
        tools, _, _ = registered(prefs={"limits_render_max_s": "3"}, visible=True)
        pid = tools["imk_project_create"](name="Promo")["item"]["id"]
        sid = tools["imk_motion_generate"](project_id=pid, template="title_card", params={"duration": 5})["scene"]["id"]
        self.assertEqual(tools["imk_motion_render"](project_id=pid, scene_id=sid)["code"], "limit_exceeded")


if __name__ == "__main__":
    unittest.main()
