"""Motion scenes: the .motion.html format and validator, the frame-exact render, the tools, the templates."""
import copy
import importlib
from pathlib import Path
import sys
import tempfile
import types
import unittest

pkg = types.ModuleType("motion_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2])]
sys.modules["motion_checks"] = pkg
motion = importlib.import_module("motion_checks.motion")
scene = importlib.import_module("motion_checks.motion.scene")
templates = importlib.import_module("motion_checks.motion.templates")
renderer = importlib.import_module("motion_checks.motion.render")

GOOD = ('<meta name="motion:duration" content="5"><meta name="motion:bpm" content="100">'
        '<meta name="motion:size" content="640x360"><canvas id="stage"></canvas>'
        '<script>function render(t,ctx,w,h){ctx.fillRect(0,0,w*t/5,h)}</script>')

# An encoder stand-in: counts the bytes ffmpeg would receive and reports frames on stdout.
COUNTER = "import sys;n=len(sys.stdin.buffer.read());open(sys.argv[1],'w').write(str(n))"


class Data:
    def __init__(self):
        self.docs = {}
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}


class Core:
    @staticmethod
    def safe_id(value): return "".join(c for c in str(value) if c.isalnum() or c in "-_")


def tools():
    return motion.build(types.SimpleNamespace(data=Data()), Core())


class SceneFormat(unittest.TestCase):
    def test_good_scene_reads_its_clock(self):
        result = scene.validate_scene(GOOD)
        self.assertTrue(result["ok"], result["errors"])
        self.assertEqual((result["duration"], result["bpm"], result["size"]), (5.0, 100.0, (640, 360)))

    def test_defaults_when_only_duration(self):
        clock = scene.parse_scene('<meta name="motion:duration" content="2">')
        self.assertEqual((clock["bpm"], clock["size"]), (scene.DEFAULT_BPM, scene.DEFAULT_SIZE))

    def test_bad_clock_refused(self):
        for meta in ('<meta name="motion:duration" content="0">', '<meta name="motion:duration" content="9999">',
                     '<meta name="motion:duration" content="nan">', ''):
            self.assertFalse(scene.validate_scene(meta + "<script>function render(t){}</script>")["ok"], meta)
        base = '<meta name="motion:duration" content="1"><script>function render(t){}</script>'
        self.assertFalse(scene.validate_scene(base + '<meta name="motion:bpm" content="5">')["ok"])
        self.assertFalse(scene.validate_scene(base + '<meta name="motion:size" content="641x360">')["ok"])
        self.assertFalse(scene.validate_scene(base + '<meta name="motion:size" content="big">')["ok"])

    def test_render_function_required(self):
        self.assertFalse(scene.validate_scene('<meta name="motion:duration" content="1"><script>var x=1</script>')["ok"])

    def test_remote_urls_and_escapes_refused(self):
        bad = ['<img src="https://x.com/a.png">', "<script>var u='http://evil.example/a'</script>",
               '<script src="a.js"></script>', '<link rel="stylesheet" href="a.css">', '<img src="//cdn.x/a.png">',
               '<div style="background:url(https://x/a.png)"></div>', '<div style="background:url(a.png)"></div>',
               "<style>@import 'a.css';</style>", "<script>fetch('a')</script>", "<script>new WebSocket('x')</script>",
               "<script>import('./a.js')</script>", "<script>eval('1')</script>", "<script>img.src='x'</script>",
               '<script type="module">1</script>', "<iframe></iframe>", "<script>new Image()</script>"]
        for extra in bad:
            result = scene.validate_scene(GOOD + extra)
            self.assertFalse(result["ok"], extra)

    def test_data_uri_allowed(self):
        self.assertTrue(scene.validate_scene(GOOD + '<img src="data:image/png;base64,AAAA">')["ok"])

    def test_word_ending_in_file_is_not_a_url(self):
        self.assertTrue(scene.validate_scene(GOOD + "<script>var profile={a:1}; var q = {profile: 2}</script>")["ok"])

    def test_frame_counts(self):
        self.assertEqual(scene.frame_count(5, 30), 150)
        times = scene.frame_times(5, 30)
        self.assertEqual((len(times), times[0], times[-1]), (150, 0.0, 149 / 30))
        self.assertEqual(scene.frame_count(0.01, 30), 1)


class Render(unittest.TestCase):
    def run_render(self, seconds, fps, frame_bytes=None, produce=None):
        size = (4, 2)
        out = Path(tempfile.mkdtemp()) / "count.txt"
        seen = []
        def raster(t, i):
            seen.append((t, i))
            return produce(t, i) if produce else b"\x01" * (size[0] * size[1] * 4)
        done = renderer.render_scene(dict(duration=seconds, size=size), raster, out.parent / "x.mp4", fps=fps,
                                     command=[sys.executable, "-c", COUNTER, str(out)])
        return done, seen, int(out.read_text())

    def test_five_seconds_at_30_fps_is_150_frames(self):
        done, seen, received = self.run_render(5, 30)
        self.assertEqual(done["frames"], 150)
        self.assertEqual(len(seen), 150)
        self.assertEqual(received, 150 * 4 * 2 * 4)
        self.assertEqual([i for _, i in seen], list(range(150)))
        self.assertAlmostEqual(seen[30][0], 1.0)

    def test_other_rates(self):
        self.assertEqual(self.run_render(2, 24)[0]["frames"], 48)
        self.assertEqual(self.run_render(1.5, 60)[0]["frames"], 90)

    def test_wrong_frame_size_fails(self):
        with self.assertRaises(renderer.RenderError):
            self.run_render(1, 10, produce=lambda t, i: b"\x00")

    def test_encoder_failure_reported(self):
        with self.assertRaises(renderer.RenderError):
            renderer.render_scene(dict(duration=1, size=(2, 2)), lambda t, i: b"\x00" * 16, "x.mp4", fps=5,
                                  command=[sys.executable, "-c", "import sys;sys.stdin.read();sys.exit(3)"])

    def test_limits(self):
        with self.assertRaises(renderer.RenderError):
            renderer.plan(5, 500)
        with self.assertRaises(renderer.RenderError):
            renderer.plan(400, 120)

    def test_encoder_command_stops_after_planned_frames(self):
        cmd = renderer.encoder_command("ffmpeg", "o.mp4", (1280, 720), 30, 150)
        self.assertEqual(cmd[cmd.index("-frames:v") + 1], "150")
        self.assertIn("1280x720", cmd)


class Templates(unittest.TestCase):
    PICTURE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="

    def test_every_template_draws_frames_and_keeps_its_ends_clear(self):
        """Three frames each in the installed Edge, wide and upright: something is drawn, it moves, overlays stay see-through."""
        import io
        import os
        from PIL import Image
        headless = importlib.import_module("motion_checks.motion.headless")
        if not headless.available():
            self.skipTest("no Edge")
        save = os.environ.get("IMK_TEMPLATE_SHEETS")
        for name in templates.library.SPECS:
            for size in ((480, 270), (270, 480)):
                with self.subTest(name, size=size):
                    html = templates.build_scene(name, dict(size="%dx%d" % size))
                    length = templates.resolve_params(name)["duration"]
                    drawn = [Image.open(io.BytesIO(raw)).convert("RGBA") for raw in headless.draw_frames(html, [.3, length * .3, length * .6], size)]
                    self.assertEqual(len(drawn), 3)
                    self.assertGreater(len(drawn[2].getcolors(200000) or [0] * 999), 8)
                    self.assertNotEqual(drawn[0].tobytes(), drawn[2].tobytes())
                    clear = drawn[2].getchannel("A").histogram()[0] / (size[0] * size[1])
                    self.assertTrue(clear > .5 if templates.library.SPECS[name].get("overlay") else clear == 0, clear)
                    if save:
                        sheet = Image.new("RGBA", (size[0] * 3, size[1]), (70, 90, 110, 255))
                        for i, image in enumerate(drawn):
                            sheet.alpha_composite(image, (i * size[0], 0))
                        sheet.convert("RGB").save(Path(save) / ("%s-%d.png" % (name, size[0])))

    def test_library_fields(self):
        self.assertEqual(len(templates.library.SPECS), 15)
        for row in templates.describe():
            kinds = {f["name"]: f["kind"] for f in row["fields"]}
            self.assertEqual(set(kinds) | {"size"}, set(row["params"]), row["id"])
            self.assertTrue(all(f["label"] for f in row["fields"]))
        self.assertIn('id="image2"', templates.build_scene("before_after", dict(image=self.PICTURE, image2=self.PICTURE)))
        self.assertEqual(templates.resolve_params("diagram", dict(items="One\n\nTwo"))["items"], ["One", "Two"])
        for name, params in (("diagram", dict(items=[])), ("diagram", dict(items=["x"] * 9)), ("podcast", dict(image="https://x/a.png")),
                             ("podcast", dict(image='data:image/png;base64,AA"><script>')), ("scorebug", dict(goal="up")), ("scorebug", dict(score=-1)),
                             ("scorebug", dict(score="many")), ("quote_card", dict(title="x" * 121))):
            with self.assertRaises(scene.SceneError, msg=str((name, params))):
                templates.build_scene(name, params)
        self.assertEqual([motion.pick_template(p) for p in ("an end screen", "chapter 2", "title for the intro", "count down")],
                         ["end_screen", "chapter_card", "title_card", "countdown"])

    def test_templates_all_valid(self):
        names = templates.template_names()
        self.assertEqual(len(names), 21)
        for name in names:
            html = templates.build_scene(name)
            result = scene.validate_scene(html)
            self.assertTrue(result["ok"], (name, result["errors"]))
            self.assertEqual(result["size"], scene.DEFAULT_SIZE)

    def test_params_apply(self):
        html = templates.build_scene("title_card", dict(title="Hello", duration=3, bpm=90, size="640x360", accent="#FF0000"))
        result = scene.validate_scene(html)
        self.assertEqual((result["duration"], result["bpm"], result["size"]), (3.0, 90.0, (640, 360)))
        self.assertIn('"Hello"', html)
        self.assertIn("#ff0000", html)

    def test_bad_params_refused(self):
        for name, params in (("title_card", dict(nope=1)), ("title_card", dict(accent="red")),
                             ("title_card", dict(duration=0)), ("title_card", dict(title="x" * 500)),
                             ("title_card", dict(title="see https://evil.example")), ("missing", {}),
                             ("countdown", dict(**{"from": 0}))):
            with self.assertRaises(scene.SceneError, msg=str((name, params))):
                templates.build_scene(name, params)

    def test_text_cannot_break_out_of_script(self):
        html = templates.build_scene("title_card", dict(title="</script><b>x"))
        self.assertEqual(html.count("</script>"), 1)


class Tools(unittest.TestCase):
    def test_generate_by_template_and_by_prompt(self):
        t = tools()
        made = t["imk_motion_generate"](project_id="p1", template="countdown", params={"from": 3, "duration": 3})
        self.assertTrue(made["ok"], made)
        self.assertEqual((made["scene"]["frames"], made["scene"]["template"]), (90, "countdown"))
        guessed = t["imk_motion_generate"](project_id="p1", prompt="a lower third for Sam")
        self.assertEqual(guessed["scene"]["template"], "lower_third")
        self.assertEqual(len(t["imk_motion_list"](project_id="p1")["scenes"]), 2)

    def test_generate_html_validated(self):
        t = tools()
        self.assertTrue(t["imk_motion_generate"](project_id="p1", html=GOOD)["ok"])
        refused = t["imk_motion_generate"](project_id="p1", html=GOOD + '<img src="https://x/a.png">')
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["code"], "invalid_scene")
        self.assertEqual(len(t["imk_motion_list"](project_id="p1")["scenes"]), 1)

    def test_edit_params_and_code(self):
        t = tools()
        sid = t["imk_motion_generate"](project_id="p1", template="title_card")["scene"]["id"]
        edited = t["imk_motion_edit"](project_id="p1", scene_id=sid, params={"duration": 2, "title": "New"})
        self.assertTrue(edited["ok"], edited)
        self.assertEqual((edited["scene"]["duration"], edited["scene"]["frames"], edited["scene"]["revision"]), (2.0, 60, 2))
        patched = t["imk_motion_edit"](project_id="p1", scene_id=sid, replace=[{"find": "easeOut(seg(t,0.2,1.1))", "replace": "1"}])
        self.assertTrue(patched["ok"], patched)
        self.assertIsNone(patched["scene"]["template"])
        self.assertFalse(t["imk_motion_edit"](project_id="p1", scene_id=sid, params={"title": "x"})["ok"])
        self.assertFalse(t["imk_motion_edit"](project_id="p1", scene_id=sid, replace=[{"find": "const P=", "replace": "fetch('x');const P="}])["ok"])
        kept = t["imk_motion_list"](project_id="p1", scene_id=sid, include_html=True)["scenes"][0]
        self.assertNotIn("fetch", kept["html"])

    def test_edit_unknown_scene(self):
        self.assertFalse(tools()["imk_motion_edit"](project_id="p1", scene_id="zzz", params={"title": "x"})["ok"])

    def test_render_needs_rasterizer(self):
        t = tools()
        sid = t["imk_motion_generate"](project_id="p1", template="title_card")["scene"]["id"]
        self.assertEqual(t["imk_motion_render"](project_id="p1", scene_id=sid)["code"], "no_rasterizer")


if __name__ == "__main__":
    unittest.main()
