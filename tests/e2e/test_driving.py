"""E2E: one 40 minute driving session becomes a trailer, a gameplay take, a feature with captions, two verticals,
a Spanish version and a delivery folder. Then things break: a lost original, a timer cropped away, an edit too many.

The session is generated: ten second pieces, one colour per moment, joined without encoding them again.
IMK_SESSION_SIZE=1920x1080 makes it as large as a real one (the release run keeps it small).
"""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

SIZE = os.environ.get("IMK_SESSION_SIZE", "320x180")
PIECE, MINUTES = 10, 40
# second in the session -> what happens there, as a colour the export can be checked for
MOMENTS = dict(start=(0, "green"), near_miss=(600, "red"), route=(900, "yellow"), wrong_way=(1000, "purple"),
               shortcut=(1200, "cyan"), jump=(1800, "magenta"), landing=(2390, "white"))
COLOURS = dict(green=(0, 128, 0), red=(255, 0, 0), yellow=(255, 255, 0), purple=(128, 0, 128), cyan=(0, 255, 255),
               magenta=(255, 0, 255), white=(255, 255, 255), blue=(0, 0, 255))
HIDDEN = dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ffmpeg(*args):
    subprocess.run([harness.FFMPEG, "-v", "error", "-y", *map(str, args)], check=True, **HIDDEN)


def session(folder):
    """The recording: 60 frames a second, 40 minutes, with sound."""
    at = {second // PIECE: colour for second, colour in MOMENTS.values()}
    at[1] = "green"  # the gameplay take is 20 seconds from the start
    for colour in {*at.values(), "blue"}:
        ffmpeg("-f", "lavfi", "-i", "color=c=%s:s=%s:r=60:d=%d" % (colour, SIZE, PIECE), "-c:v", "libopenh264", "-b:v", "2M", "-g", "120",
               "-pix_fmt", "yuv420p", folder / (colour + ".mp4"))
    listed = folder / "pieces.txt"
    listed.write_text("".join("file '%s.mp4'\n" % at.get(n, "blue") for n in range(MINUTES * 60 // PIECE)), "utf-8")
    out = folder / "driving-session.mp4"
    ffmpeg("-f", "concat", "-safe", "0", "-i", listed, "-f", "lavfi", "-i", "sine=f=220:r=48000:d=%d" % (MINUTES * 60),
           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-shortest", out)
    return out


def colour_of(rgb):
    return min(COLOURS, key=lambda name: sum((a - b) ** 2 for a, b in zip(COLOURS[name], rgb)))


SRT = """1
00:00:06,000 --> 00:00:09,000
Welcome to Shortcut Island

2
00:00:19,000 --> 00:00:23,000
This way costs you 12 seconds

3
00:00:37,000 --> 00:00:41,000
Code 1234-5678-9012, take the tunnel
"""


class Driving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.host = h = harness.Host()
        cls.addClassCleanup(h.close)
        cls.film = session(h.tmp)
        cls.pid = h.call("imk_project_create", name="Driving")["item"]["id"]
        linked = h.call("imk_media_link", project_id=cls.pid, path=str(cls.film))
        cls.rec = linked["item"]["id"]
        done = h.wait("imk_media_ingest_get", lambda r: r["item"]["status"] not in ("queued", "running"), seconds=1800, job_id=linked["job"]["id"])
        assert done["item"]["status"] == "completed", done

    def call(self, tool, **kw):
        return self.host.call(tool, project_id=self.pid, **kw)

    def now(self):
        return self.host.revision(self.pid)

    def video(self, name):
        """A new, empty video."""
        made = self.call("imk_sequence_new", payload=dict(mode="trailer", name=name), expected_revision=self.now())["item"]["video"]
        self.assertEqual(next(q["name"] for q in made["seqs"] if q["id"] == made["seqCur"]), name)
        return made["seqCur"]

    def of_mode(self, mode):
        return next(q["id"] for q in self.call("imk_project_get")["item"]["video"]["seqs"] if q["vMode"] == mode)

    def edit(self, sid, *commands):
        """Try it, then save exactly that, like an agent does; the ids of the clips each command made."""
        same = dict(sequence_id=sid, base_revision=self.now(), operation_id=os.urandom(6).hex(), fps=60)
        self.call("imk_edit_batch", mode="dry_run", commands=list(commands), **same)
        self.assertEqual(self.now(), same["base_revision"], "a try saves nothing")
        return [c.get("new_clips") for c in self.call("imk_edit_batch", mode="commit", **same)["commands"]]

    def cut(self, sid, *spans):
        return [ids[0] for ids in self.edit(sid, *(dict(op="append", media_id=self.rec, **{"in": a, "out": b}) for a, b in spans))]

    def clips(self, sid):
        return self.call("imk_timeline_get", sequence_id=sid)["item"]["clips"]

    def checks(self, sid):
        got = self.call("imk_render_config", sequence_id=sid, kind="mp4")["readiness"]["checks"]
        return {c["id"] for c in got if not c["ok"]} - {"manual_rules"}  # those a person ticks

    def test_trailer_shows_each_moment(self):
        sid, at = self.of_mode("trailer"), 0
        plan = [("near_miss", 3), ("route", 5), ("shortcut", 7), ("jump", 6), ("landing", 3)]
        self.cut(sid, *((MOMENTS[name][0], MOMENTS[name][0] + long) for name, long in plan))
        self.assertEqual(self.checks(sid), set())
        out = self.host.export(self.pid, sid)
        self.assertAlmostEqual(harness.probe(out)["duration"], 24, delta=.05)
        for name, long in plan:
            for t in (at + .1, at + long - .1):
                self.assertEqual(colour_of(harness.frame_rgb(out, t)), MOMENTS[name][1], (name, t))
            at += long

    def test_gameplay_is_every_frame_of_one_take(self):
        sid = self.of_mode("gameplay")
        take, = self.cut(sid, (0, 20))
        self.assertEqual(self.checks(sid), set())
        out = self.host.export(self.pid, sid)
        count = subprocess.run([harness.FFPROBE, "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries",
                                "stream=nb_read_packets,avg_frame_rate", "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True, **HIDDEN).stdout
        self.assertEqual(count.strip().split(","), ["60/1", "1200"])
        self.edit(sid, dict(op="clip_patch", clip_id=take, patch=dict(sat=1.2)))
        self.assertEqual(self.checks(sid), {"single_unedited_take"})
        self.call("imk_edit_batch_undo")
        self.assertEqual(self.checks(sid), set())

    def test_feature_with_captions_and_a_spanish_version(self):
        sid = self.video("Feature")
        ids = self.cut(sid, (0, 18), (1000, 1010), (900, 908), (1200, 1210), (1800, 1810), (1200, 1212), (2388, 2400))
        self.edit(sid, dict(op="place_text", preset_id="lower", time=1, track="__top", **{"as": "title"}),
                  dict(op="clip_patch", clip_id="$title", patch=dict(text="Shortcut Island", out=7)),
                  dict(op="imk_clip_retime", clip_id=ids[5], ramp=[dict(at=60, speed=1), dict(at=63, speed=.5)]),
                  dict(op="imk_transition_set", clip_id=ids[1], name="dipBlack", seconds=.6))
        long = max(c["start"] + (c["out"] - c["in"]) for c in self.clips(sid) if c["id"] == ids[6])
        self.assertGreater(long, 82, "the replay in slow motion pushes the end back")
        self.call("imk_music_generate", style="lofi", bpm=120, bars=4, sequence_id=sid, at=0)
        self.call("imk_captions_import", sequence_id=sid, text=SRT, language="en")
        found = self.call("imk_captions_check", sequence_id=sid)["problems"]
        self.assertEqual([(p["code"], p["at"]) for p in found], [("covered", 6)], "the title lies on the first caption")
        title = next(c for c in self.clips(sid) if c.get("text") == "Shortcut Island")
        self.edit(sid, dict(op="clip_patch", clip_id=title["id"], patch=dict(out=4)))
        self.assertEqual(self.call("imk_captions_check", sequence_id=sid)["problems"], [])

        self.call("imk_speech_words", words=["Shortcut Island"])
        es = self.call("imk_version_create", sequence_id=sid, language="es", expected_revision=self.now())["version"]["id"]
        left = {row["text"].split()[0]: row for row in self.call("imk_captions_translate", sequence_id=es, language="es")["left"]}
        self.assertEqual({w: row["keep"] for w, row in left.items()}, dict(Welcome=["Shortcut Island"], This=["12"], Code=["1234-5678-9012"]))
        lines = {left["Welcome"]["id"]: "Bienvenido a la isla del atajo", left["This"]["id"]: "Este camino te cuesta 12 segundos",
                 left["Code"]["id"]: "Código 1234-5678-9012, toma el túnel"}
        refused = self.call("imk_captions_translate", sequence_id=es, language="es", lines=lines)["refused"]
        self.assertEqual([row["missing"] for row in refused], [["Shortcut Island"]], "a lost name is not taken")
        lines[left["Welcome"]["id"]] = "Bienvenido a Shortcut Island"
        done = self.call("imk_captions_translate", sequence_id=es, language="es", lines=lines)
        self.assertEqual((done["left_total"], done["refused"]), (0, []))
        english = self.call("imk_captions_get", sequence_id=es)
        spanish = self.call("imk_captions_get", sequence_id=es, track_id=done["track_id"])
        self.assertEqual([(c["start"], c["end"]) for c in spanish["captions"]], [(c["start"], c["end"]) for c in english["captions"]])
        self.assertIn("túnel", spanish["captions"][2]["text"])
        self.assertEqual(len(self.call("imk_captions_get", sequence_id=sid)["tracks"]), 1, "the main video keeps its own")

        files = self.deliver(dict(place="youtube", sequence_id=sid))["youtube"]
        self.assertAlmostEqual(harness.probe(files["path"])["duration"], long, delta=.1)
        self.assertIn("take the tunnel", next(Path(files["path"]).parent.glob("*.srt")).read_text("utf-8"))

    def deliver(self, *rows):
        self.call("imk_delivery_rows", rows=[dict(kind="mp4", resolution=480, **row) for row in rows], texts=dict(title="Driving"))
        self.call("imk_delivery_export")
        got = self.host.wait("imk_delivery_status", lambda out: not out["running"], seconds=1500, project_id=self.pid)
        self.assertEqual({p: (i["status"], i["error"]) for p, i in got["items"].items()}, {row["place"]: ("succeeded", "") for row in rows}, self.host.logs[-5:])
        return got["items"]

    def test_two_verticals_keep_driver_and_timer(self):
        rows, bottom = [], dict(driver=[.02, .55, .2, .4], timer=[.8, .03, .16, .07])
        for name, place, opening in (("Short A", "youtube_shorts", "landing"), ("Short B", "tiktok", "near_miss")):
            sid = self.video(name)
            start = MOMENTS[opening][0]
            ids = self.cut(sid, (start, start + 3), (1200, 1209), (1800, 1806))
            tall = self.call("imk_version_create", sequence_id=sid, format="9:16", expected_revision=self.now())["version"]["id"]
            for clip in ids:
                for what, box in bottom.items():
                    self.call("imk_frame_keep", sequence_id=sid, clip_id=clip, name=what, box=box, expected_revision=self.now())
            hidden = self.call("imk_version_check", version_id=tall)["problems"]
            self.assertEqual({p["name"] for p in hidden}, set(bottom), "a crop from the middle loses both, and says so")
            self.call("imk_version_reframe", version_id=tall, expected_revision=self.now())
            self.assertEqual(self.call("imk_version_check", version_id=tall)["problems"], [])
            rows.append((sid, ids, tall, dict(place=place, sequence_id=tall)))
        sid, ids, tall, _ = rows[0]
        layout = [c["layout"] for c in self.clips(tall)]
        self.edit(sid, dict(op="ripple", clip_id=ids[1], edge="out", delta=-1), dict(op="clip_patch", clip_id=ids[2], patch=dict(sat=.5)))
        self.call("imk_version_apply", sequence_id=sid, expected_revision=self.now())
        self.assertEqual([(c["in"], c["out"], c.get("sat", 1)) for c in self.clips(tall)], [(2390, 2393, 1), (1200, 1208, 1), (1800, 1806, .5)])
        self.assertEqual([c["layout"] for c in self.clips(tall)], layout, "its own framing stays")
        files = self.deliver(*(row for *_, row in rows))
        for (*_, row), opening, long in zip(rows, ("white", "red"), (17, 18)):
            info = files[row["place"]]
            self.assertAlmostEqual(info["media"]["width"] / info["media"]["height"], 9 / 16, 2)
            self.assertEqual(round(float(info["media"]["fps"])), 60)
            self.assertAlmostEqual(harness.probe(info["path"])["duration"], long, delta=.1)
            self.assertEqual(colour_of(harness.frame_rgb(info["path"], 1)), opening)

    def test_what_breaks_says_what_to_do(self):
        sid = self.video("Broken")
        first, _ = self.cut(sid, (1200, 1206), (1800, 1802))
        self.edit(sid, dict(op="clip_patch", clip_id=first, patch=dict(anim=[dict(t=n / 8, x=n % 5) for n in range(33)])))
        self.assertEqual(len(next(c for c in self.clips(sid) if c["id"] == first)["anim"]), 33)
        answer = self.host.tools["imk_edit_batch"](project_id=self.pid, sequence_id=sid, base_revision=self.now(), operation_id="too-many", fps=60,
                                                   commands=[dict(op="clip_patch", clip_id=first, patch=dict(anim=[dict(t=n / 99, x=0) for n in range(501)]))])
        self.assertIn("at most 500 keys", answer["error"])

        away = self.film.with_name("elsewhere")
        away.mkdir()
        self.film.rename(away / "renamed.mp4")
        answer = self.host.tools["imk_export_sequence"](project_id=self.pid, sequence_id=sid, kind="mp4", resolution=480, expected_revision=self.now(), wait_seconds=120)
        self.assertEqual((answer["ok"], answer["item"]["error"]["code"]), (False, "source_moved"))
        self.assertIn('"driving-session.mp4" is not where it was', answer["error"])
        self.assertNotIn(str(self.host.tmp), str(answer["error"]))
        found = self.call("imk_library_relink", path=str(away))["item"]
        found = self.host.wait("imk_library_relink_status", lambda r: r["item"]["status"] != "running", job_id=found["id"])["item"]
        self.assertEqual([row["file"] for row in found["found"]], ["renamed.mp4"])
        out = self.host.export(self.pid, sid)
        self.assertEqual([colour_of(harness.frame_rgb(out, t)) for t in (3, 7)], ["cyan", "magenta"])


if __name__ == "__main__":
    unittest.main()
