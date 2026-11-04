"""Agents get compact tool answers; panel RPCs keep the full documents.

A 41-clip project's imk_timeline_get was ~59 KB for an agent (every sequence, every media row
with frame refs and hashes, every clip with ~25 default fields) and edits echoed the project.
"""
import asyncio
import importlib
import json
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("compact_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["compact_checks"] = pkg
compact = importlib.import_module("compact_checks.automation.compact")
CLIP0 = importlib.import_module("compact_checks.edit.presets").CLIP0


def clip(i, **extra):
    return dict(CLIP0, id="c%d" % i, mediaId="m%d" % (i % 3), track="V1", start=i * 2.0, **{"in": 0, "out": 2}, **extra)


def media(i):
    return dict(id="m%d" % i, name="clip %d.mp4" % i, kind="video", mime="video/mp4", asset_ref="a%d" % i,
                duration=12.5, w=1920, h=1080, fps="30", has_audio=True, ingest_status="ready", ingest_job_id="j%d" % i,
                frame_refs=["f%d" % k for k in range(8)], frame_samples=[dict(asset_ref="f", source_seconds=k) for k in range(8)],
                sha256="0" * 64, metadata_sha256="0" * 64, source_stat=dict(size="1", inode="2"), wave_ref="w",
                probe_version="ffprobe 9", hue=48, scenes=[dict(id=k, start=k, end=k + 1) for k in range(5)])


def project(n=40):
    clips = [clip(i) for i in range(n)] + [dict(clip(99, kind="text", text="TITLE", size=96, font="Geist", glow=False,
                                                     outline=0, outlineColor="var(--bg)", align="center"), mediaId=None)]
    seq = dict(id="s1", name="Trailer 1", vMode="trailer", aspect="16:9", target=24, clips=clips, markers=[],
               lanes=[dict(id="V1", main=True, hide=False, lock=False, mute=False)], inPt=None, outPt=None, ga={})
    other = dict(seq, id="s2", name="Gameplay 1", clips=[])
    video = dict(seqCur="s1", seqs=[seq, other], clips=clips, lanes=seq["lanes"], media=[media(i) for i in range(3)],
                 exports={"x": {"big": "y" * 2000}}, aspect="16:9", markers=[], vMode="trailer", target=24)
    return dict(id="p1", name="Promo", revision=42, thumbs={"box": {}, "adj": {}}, variants={"A": {"art": "x" * 500}},
                video=video, created=1, updated=2, schema_version=1)


class Shapes(unittest.TestCase):
    def test_timeline_get_keeps_the_paths_agents_use(self):
        full = dict(ok=True, item=project()["video"], revision=42)
        out = compact.compact("imk_timeline_get", full, dict(sequence_id="s1"))
        item = out["item"]
        self.assertEqual(out["revision"], 42)
        self.assertEqual(item["id"], "s1")
        self.assertEqual(len(item["clips"]), 41)
        self.assertEqual(item["clips"][0], dict(id="c0", mediaId="m0", track="V1", start=0.0, **{"in": 0, "out": 2}))
        self.assertNotIn("glow", item["clips"][-1])
        self.assertEqual(item["clips"][-1]["text"], "TITLE")
        self.assertEqual({m["id"] for m in item["media"]}, {"m0", "m1", "m2"})
        self.assertEqual([s["id"] for s in item["seqs"]], ["s1", "s2"])
        self.assertLess(len(json.dumps(out)), len(json.dumps(full)) / 3)

    def test_project_get_keeps_ids_revision_sequences_and_media(self):
        full = dict(ok=True, item=project())
        item = compact.compact("imk_project_get", full)["item"]
        self.assertEqual((item["id"], item["revision"], item["video"]["seqCur"]), ("p1", 42, "s1"))
        self.assertEqual(item["video"]["seqs"][0]["clip_count"], 41)
        row = item["video"]["media"][0]
        self.assertEqual((row["id"], row["ingest_job_id"], row["asset_ref"], row["scenes"]), ("m0", "j0", "a0", 5))
        for noise in ("frame_refs", "sha256", "source_stat", "probe_version", "hue", "frame_samples"):
            self.assertNotIn(noise, row)
        for gone in ("thumbs", "variants", "created"):
            self.assertNotIn(gone, item)

    def test_edits_echo_a_summary_not_the_project(self):
        full = dict(ok=True, item=project(), revision=43, made=[["c1"]])
        out = compact.compact("imk_timeline_clip_patch", full)
        self.assertEqual((out["revision"], out["made"]), (43, [["c1"]]))
        self.assertNotIn("clips", out["item"]["video"])
        self.assertLess(len(json.dumps(out)), 2500)

    def test_render_job_drops_its_frozen_request_only(self):
        job = dict(ok=True, job_id="j", status="succeeded", item=dict(id="j", status="succeeded", progress=100,
                   request=dict(output=dict(width=1920), sequence=dict(clips=[1] * 500)), lease_until=5,
                   error=None), files=[dict(manifest=dict(local_output_path="C:/x.mp4", sha256="0" * 64))])
        out = compact.compact("imk_export_sequence", job)
        self.assertNotIn("request", out["item"])
        self.assertEqual(out["files"][0]["manifest"]["local_output_path"], "C:/x.mp4")
        self.assertEqual(out["item"]["status"], "succeeded")

    def test_artwork_answers_keep_their_own_fields(self):
        answer = dict(ok=True, variants={"A": {"art": "x"}}, thumbs={"box": {}}, preview="p", policy={}, exports=[1])
        self.assertEqual(compact.compact("imk_artwork_get", answer), answer)

    def test_unexpected_shapes_pass_through(self):
        self.assertEqual(compact.compact("imk_x", [1, 2]), [1, 2])
        self.assertEqual(compact.compact("imk_x", "text"), "text")


class Registration(unittest.TestCase):
    def test_agent_tool_is_compact_and_rpc_keeps_the_full_function(self):
        registered = {}

        class Api:
            data = "shared"

            def tool(self, fn=None, **options):
                def keep(f):
                    registered[options["name"]] = f
                    return f
                return keep(fn) if fn else keep

        api = compact.agent_api(Api())
        self.assertEqual(api.data, "shared")

        @api.tool(name="imk_project_get", listener=False)
        def imk_project_get(project_id=""):
            return dict(ok=True, item=project())
        full = imk_project_get(project_id="p1")
        agent = registered["imk_project_get"](project_id="p1")
        self.assertIn("thumbs", full["item"])
        self.assertNotIn("thumbs", agent["item"])
        self.assertIs(registered["imk_project_get"].__wrapped__, imk_project_get)
        self.assertIs(compact.agent_api(api), api)

        @api.tool(name="imk_async", listener=False)
        async def imk_async():
            return dict(ok=True, item=project())
        self.assertNotIn("thumbs", asyncio.run(registered["imk_async"]())["item"])


if __name__ == "__main__":
    unittest.main()
