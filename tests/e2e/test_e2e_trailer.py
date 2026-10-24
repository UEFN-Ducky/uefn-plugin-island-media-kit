"""E2E: a "recorded" gameplay clip cut with imk_shots into a titled 12 s trailer.

An ffmpeg test source stands in for capture: 3 s of red warm-up, then 6 s of blue gameplay.
imk_shots finds the cut; the clip is split there and the warm-up ripple-deleted. A title scene
(green) goes before it, an end card (yellow) after, music under all of it, then a backend export.
"""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

TITLE, GAMEPLAY, END = 3.0, 6.0, 3.0
TOTAL = TITLE + GAMEPLAY + END


def paint(job):
    return (255, 220, 0) if "THE END" in job["html"] else (0, 200, 0)


def dominant(rgb):
    r, g, b = rgb
    if b > max(r, g):
        return "blue"
    if r > 150 and g > 150:
        return "yellow"
    return "green" if g > r else "red"


class Trailer(unittest.TestCase):
    def setUp(self):
        self.host = harness.Host(paint=paint)

    def tearDown(self):
        self.host.close()

    def recording(self):
        path = self.host.tmp / "gameplay-recording.mp4"
        subprocess.run([harness.FFMPEG, "-v", "error", "-y",
                        "-f", "lavfi", "-i", "color=c=red:s=320x180:r=30:d=3",
                        "-f", "lavfi", "-i", "color=c=blue:s=320x180:r=30:d=6",
                        "-f", "lavfi", "-i", "sine=f=330:d=9:sample_rate=48000",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
                        "-c:v", "libopenh264", "-b:v", "1M", "-c:a", "aac", "-shortest", str(path)], check=True)
        return path

    def test_title_gameplay_end_card(self):
        h = self.host
        pid = h.call("imk_project_create", name="Trailer")["item"]["id"]
        seq = h.call("imk_project_get", project_id=pid)["item"]["video"]["seqCur"]

        # The "recording" joins Media as a linked original, like Record → Stop does.
        linked = h.call("imk_media_link", project_id=pid, path=str(self.recording()))
        rec = linked["item"]["id"]
        h.wait("imk_media_ingest_get", lambda r: r["item"]["status"] not in ("queued", "running"), job_id=linked["job"]["id"])
        row = next(m for m in h.call("imk_project_get", project_id=pid)["item"]["video"]["media"] if m["id"] == rec)
        self.assertEqual(row["ingest_status"], "ready", row)

        shots = h.call("imk_shots_start", project_id=pid, media_id=rec)["item"]["id"]
        done = h.wait("imk_shots_get", lambda r: r["item"]["status"] in ("completed", "failed"), job_id=shots)
        cuts = [c["seconds"] for c in done["item"]["result"]["cuts"]]
        self.assertEqual(len(cuts), 1, cuts)
        self.assertAlmostEqual(cuts[0], 3.0, delta=.05)

        title = h.call("imk_motion_generate", project_id=pid, template="title_card",
                       params=dict(title="DUCK ISLAND", duration=TITLE, size="320x180"))["scene"]
        end = h.call("imk_motion_generate", project_id=pid, template="title_card",
                     params=dict(title="THE END", duration=END, size="320x180"))["scene"]
        made = [h.call("imk_motion_place", project_id=pid, scene_id=title["id"], sequence_id=seq, at=0)]

        # Gameplay after the title, cut at the detected shot; the warm-up is ripple-deleted.
        h.call("imk_timeline_place_media", project_id=pid, sequence_id=seq, payload=dict(media_id=rec, time=TITLE),
               context={}, expected_revision=h.revision(pid))
        clip = next(c for c in h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"] if c["mediaId"] == rec)
        h.call("imk_timeline_split", project_id=pid, sequence_id=seq, payload=dict(clip_ids=[clip["id"]]),
               context=dict(tNow=TITLE + cuts[0]), expected_revision=h.revision(pid))
        warmup = min((c for c in h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"]
                      if c["mediaId"] == rec), key=lambda c: c["start"])
        h.call("imk_timeline_delete", project_id=pid, sequence_id=seq, payload=dict(clip_ids=[warmup["id"]], ripple=True),
               context={}, expected_revision=h.revision(pid))

        made.append(h.call("imk_motion_place", project_id=pid, scene_id=end["id"], sequence_id=seq, at=TITLE + GAMEPLAY))
        for m in made:  # ponytail: imk_motion_place doesn't probe its mp4 yet (native export needs the FPS).
            h.call("imk_media_probe", project_id=pid, media_id=m["media_id"], expected_revision=h.revision(pid))
        h.call("imk_music_generate", project_id=pid, style="lofi", bpm=120, bars=6, sequence_id=seq, at=0)

        clips = h.call("imk_timeline_get", project_id=pid, sequence_id=seq)["item"]["clips"]
        media = {m["id"]: m for m in h.call("imk_project_get", project_id=pid)["item"]["video"]["media"]}
        video = sorted((c for c in clips if media[c["mediaId"]]["kind"] == "video"), key=lambda c: c["start"])
        order = [c["mediaId"] for c in video]
        self.assertEqual(order, [made[0]["media_id"], rec, made[1]["media_id"]])
        ends = [round(c["start"] + (c["out"] - c["in"]) / c.get("speed", 1), 3) for c in video]
        self.assertEqual(ends, [TITLE, TITLE + GAMEPLAY, TOTAL])

        out = h.export(pid, seq, kind="mp4")
        info = harness.probe(out)
        colors = [dominant(harness.frame_rgb(out, t)) for t in (1.5, TITLE + 3, TITLE + GAMEPLAY + 1.5)]
        print("trailer:", info, colors)
        self.assertEqual(colors, ["green", "blue", "yellow"])
        self.assertLessEqual(abs(info["duration"] - TOTAL), .1, info)
        self.assertEqual(sorted(info["streams"]), ["audio", "video"])


if __name__ == "__main__":
    unittest.main()
