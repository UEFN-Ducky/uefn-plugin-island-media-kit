"""Transparent video layers (VP9 WebM with alpha, ProRes 4444) keep their alpha in exports and proxies.

FFmpeg's built-in VP8/VP9 decoders ignore the WebM alpha plane, so a transparent overlay used to
export as a black box over the lanes beneath it, and every proxy was opaque H.264.
"""
import importlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from test_effects_blends import EXE, graphmod

linked = importlib.import_module("render_checks.media.linked")
probe = importlib.import_module("render_checks.media.probe")
COLORS = dict(bg=[10, 10, 12, 1], **{"fg-inverse": [255, 255, 255, 1]}, amber=[255, 176, 0, 1], blue=[60, 140, 255, 1],
              green=[60, 200, 120, 1], red=[230, 70, 70, 1], **{"border-light": [60, 60, 70, 1]})


def run(argv):
    return subprocess.run(argv, capture_output=True, timeout=60)


def alpha_webm(folder):
    """2 s, 64x48: opaque blue on the left half, fully transparent on the right half."""
    path = Path(folder) / "overlay.webm"
    done = run([EXE, "-v", "error", "-f", "lavfi", "-i",
                "color=c=black@0:s=64x48:r=30:d=2,format=rgba,drawbox=x=0:y=0:w=32:h=48:color=blue@1:t=fill:replace=1",
                "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-b:v", "0", "-crf", "20", str(path)])
    if done.returncode:
        raise unittest.SkipTest("This FFmpeg cannot write VP9 with alpha: " + done.stderr.decode(errors="replace")[-200:])
    return path


class DecoderChoice(unittest.TestCase):
    def test_vp8_and_vp9_videos_decode_with_libvpx(self):
        self.assertEqual(graphmod.source_decoder(dict(kind="video", codec="vp9")), ["-c:v", "libvpx-vp9"])
        self.assertEqual(graphmod.source_decoder(dict(kind="video", codec="VP8")), ["-c:v", "libvpx"])
        self.assertEqual(graphmod.source_decoder(dict(kind="video", video_codec="vp9", codec="opus")), ["-c:v", "libvpx-vp9"])

    def test_other_sources_keep_ffmpegs_default_decoder(self):
        for media in (dict(kind="video", codec="h264"), dict(kind="video", codec="prores"),
                      dict(kind="image", codec="vp9"), dict(kind="audio", codec="opus"), {}, None):
            with self.subTest(media=media):
                self.assertEqual(graphmod.source_decoder(media), [])

    def test_stream_alpha_detection(self):
        yes = [dict(pix_fmt="yuva444p12le"), dict(pix_fmt="argb"), dict(pix_fmt="rgba"), dict(pix_fmt="gbrap"),
               dict(pix_fmt="yuv420p", **{"tag:alpha_mode": "1"}), dict(pix_fmt="yuv420p", **{"tag:ALPHA_MODE": "1"})]
        no = [dict(pix_fmt="yuv420p"), dict(pix_fmt="rgb24"), dict(pix_fmt="gbrp"), dict(pix_fmt="yuv420p", **{"tag:alpha_mode": "0"}), {}, None]
        for s in yes:
            self.assertTrue(probe.stream_has_alpha(s), s)
        for s in no:
            self.assertFalse(probe.stream_has_alpha(s), s)

    def test_alpha_sources_get_a_vp9_alpha_proxy_first(self):
        encoders = {"h264_nvenc", "libx264", "libvpx-vp9"}
        rows = linked.proxy_encoders(encoders, alpha=True)
        self.assertEqual(rows[0][0], "libvpx-vp9-alpha")
        self.assertEqual(rows[0][1], "webm")
        self.assertIn("yuva420p", rows[0][2])
        self.assertEqual([r[0] for r in rows[1:]], [r[0] for r in linked.proxy_encoders(encoders)])
        self.assertNotIn("libvpx-vp9-alpha", [r[0] for r in linked.proxy_encoders(encoders)])
        self.assertEqual(linked.proxy_encoders({"h264_nvenc"}, alpha=True)[0][0], "h264_nvenc")  # no VP9: opaque proxy


class AlphaThroughFFmpeg(unittest.TestCase):
    def test_transparent_webm_overlay_shows_the_lane_beneath(self):
        with tempfile.TemporaryDirectory() as folder:
            red = Path(folder) / "red.nut"
            run([EXE, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x48:r=30:d=2,format=rgb24", "-c:v", "rawvideo", str(red)])
            overlay = alpha_webm(folder)
            clips = [dict(id="bg", mediaId="r", track="v", start=0, **{"in": 0, "out": 1}, speed=1),
                     dict(id="fg", mediaId="o", track="top", start=0, **{"in": 0, "out": 1}, speed=1)]
            request = dict(output=dict(width=64, height=48, fps="30", container="webm"),
                           range=dict(start=0, duration=1), render_context=dict(colors=COLORS),
                           media=[dict(id="r", kind="video", codec="rawvideo", w=64, h=48, has_audio=False),
                                  dict(id="o", kind="video", codec="vp9", w=64, h=48, has_audio=False)],
                           sequence=dict(lanes=[dict(id="top"), dict(id="v")], clips=clips))
            plan = graphmod.compile_graph(request, {"r": str(red), "o": str(overlay)})
            argv = plan["input_arguments"]
            at = argv.index(str(overlay))
            self.assertIn("libvpx-vp9", argv[at - 6:at])
            self.assertNotIn("libvpx-vp9", argv[argv.index(str(red)) - 6:argv.index(str(red))])
            graph = plan["filter_complex"].rsplit(";", 1)[0] + ";[aout]anullsink;[mix1]trim=end_frame=30,format=rgb24[vout]"
            done = run([EXE, "-v", "error", "-filter_complex_threads", "1", *argv, "-filter_complex", graph,
                        "-map", "[vout]", "-frames:v", "30", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
            self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
            raw = done.stdout
            self.assertEqual(len(raw), 30 * 64 * 48 * 3)

            def px(x, y, frame=15):
                i = (frame * 64 * 48 + y * 64 + x) * 3
                return tuple(raw[i:i + 3])
            self.assertGreater(px(10, 24)[2], 200)   # left: the overlay's opaque blue
            self.assertGreater(px(52, 24)[0], 200)   # right: transparent, so the red lane shows through
            self.assertLess(px(52, 24)[2], 60)       # (it was a black box before)

    def test_alpha_proxy_keeps_transparency(self):
        with tempfile.TemporaryDirectory() as folder:
            overlay = alpha_webm(folder)
            label, extension, video_args = linked.proxy_encoders({"libvpx-vp9"}, alpha=True)[0]
            out = Path(folder) / ("proxy." + extension)
            decoder = graphmod.source_decoder(dict(kind="video", codec="vp9"))
            done = run([EXE, "-nostdin", "-hide_banner", "-v", "error", "-xerror", *decoder, "-i", str(overlay),
                        "-map", "0:v:0", "-vf", "scale=-2:min(720\\,ih)", *video_args, "-an", "-f", extension, str(out)])
            self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
            rgba = run([EXE, "-v", "error", "-c:v", "libvpx-vp9", "-i", str(out), "-frames:v", "1",
                        "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"]).stdout
            self.assertEqual(len(rgba), 64 * 48 * 4)
            self.assertGreater(rgba[(24 * 64 + 10) * 4 + 3], 200)  # opaque half stays opaque
            self.assertLess(rgba[(24 * 64 + 52) * 4 + 3], 30)      # transparent half stays transparent


if __name__ == "__main__":
    unittest.main()
