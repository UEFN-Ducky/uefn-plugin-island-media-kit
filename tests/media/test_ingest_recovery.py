"""Large-file ingest: bounded metadata probe, throttled checks, orphan resume and retry."""
import copy
import importlib
from pathlib import Path
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

pkg = types.ModuleType("recovery_checks")
pkg.__path__ = [str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["recovery_checks"] = pkg
linked = importlib.import_module("recovery_checks.media.linked")
probe = importlib.import_module("recovery_checks.media.probe")
shots = importlib.import_module("recovery_checks.media.shots")
contracts = importlib.import_module("recovery_checks.contracts")


class Data:
    def __init__(self): self.docs = {}
    def scope(self): return dict(kind="local", readOnly=False)
    def get(self, key, **kw): return copy.deepcopy(self.docs.get(key))
    def put(self, key, value, **kw): self.docs[key] = copy.deepcopy(value)
    def items(self, prefix=""): return {k: copy.deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}
    def delete(self, key): self.docs.pop(key, None)


def linked_project(data):
    api = types.SimpleNamespace(data=data, plugin_id="fixture", is_enabled=lambda: True,
        changeset=types.SimpleNamespace(record=lambda **kw: None))
    core = contracts.Core(api)
    pid = contracts.build(api, core)["imk_project_create"]("Recovery")["item"]["id"]
    path = types.SimpleNamespace(is_absolute=lambda: True, resolve=lambda **kw: path, suffix=".mp4", name="big.mp4")
    identity = dict(size=7536043369, mtime_ns=1, device=2, inode=3)
    with patch.object(linked, "Path", return_value=path), patch.object(linked, "_identity", return_value=identity), \
            patch.object(linked.threading, "Thread") as worker:
        actions = linked.build(api, core)
        result = actions["imk_media_link"](pid, "absolute-source")
    assert result["ok"], result
    return api, core, actions, pid, result["item"], identity


class BoundedProbe(unittest.TestCase):
    def test_bounded_probe_reads_a_packet_sample_not_the_whole_file(self):
        seen = {}
        def runner(argv, data, asset, consume, cancel, timeout=60):
            seen["argv"] = list(argv)
            consume("stream|index=0|codec_type=video|codec_name=h264|width=1920|height=1080|avg_frame_rate=60/1|r_frame_rate=60/1|time_base=1/15360|duration=13190.6")
            consume("stream|index=1|codec_type=audio|codec_name=aac|channels=2|sample_rate=48000|duration=13190.2")
            consume("format|format_name=mov,mp4|duration=13190.633333")
            for i in range(4):
                consume("frame|media_type=video|stream_index=0|best_effort_timestamp_time=" + str(i / 60) + "|duration_time=0.016667")
            consume("frame|media_type=audio|stream_index=1|best_effort_timestamp_time=0|duration_time=0.021|nb_samples=1024")
            return dict(ok=True)
        observed = dict(ffprobe_available=True, checked_at=int(time.time() * 1000), ffprobe_version="x")
        with patch.object(probe, "observed_runtime", return_value=observed), \
                patch.object(probe, "_helper", return_value=(lambda: ("ffmpeg", "ffprobe"), None)):
            result = probe.inspect_source(Data(), dict(mime="video/mp4", sha256="a" * 64), runner=runner, bounded=True)
            bounded_argv = seen["argv"]
            unbounded = probe.inspect_source(Data(), dict(mime="video/mp4", sha256="a" * 64), runner=runner)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["duration"], 13190.633333)
        self.assertEqual(result["fps"], "60")
        self.assertIn("-read_intervals", bounded_argv)
        self.assertEqual(bounded_argv[bounded_argv.index("-read_intervals") + 1], "%+#" + str(probe.SAMPLE_PACKETS))
        self.assertTrue(unbounded["ok"])
        self.assertNotIn("-read_intervals", seen["argv"])

    def test_frames_still_missing_where_the_sample_stops_do_not_change_the_rate(self):
        # Three B-frames: the last P frame is there already, the ones before it are not.
        times = [i / 30 for i in range(246)] + [248 / 30]
        rates = []
        for cut in (True, False):
            seen = probe._Cadence(cut=cut)
            for t in times:
                seen.line("frame|media_type=video|stream_index=0|best_effort_timestamp_time=%.6f" % t)
            rates.append(seen.fps(0, dict(avg_frame_rate="30/1", r_frame_rate="30/1", time_base="1/15360")))
        self.assertEqual(rates[0], "30")
        self.assertNotEqual(rates[1], "30")  # a whole file with such a gap has it for real

    def test_stale_runtime_observation_is_refreshed_not_refused(self):
        # With the panel hidden nobody re-runs the bounded runtime probes; the probe does it itself.
        def runner(argv, data, asset, consume, cancel, timeout=60):
            consume("stream|index=0|codec_type=audio|codec_name=pcm_s16le|channels=1|sample_rate=22050|duration=2.0")
            consume("format|format_name=wav|duration=2.0")
            consume("frame|media_type=audio|stream_index=0|best_effort_timestamp_time=0|duration_time=2.0|nb_samples=44100")
            return dict(ok=True)
        stale = dict(ffprobe_available=True, checked_at=int(time.time() * 1000) - 600000)
        fresh = dict(ffprobe_available=True, checked_at=int(time.time() * 1000))
        seen = iter([stale, fresh])
        refreshed = []
        with patch.object(probe, "observed_runtime", side_effect=lambda: next(seen)), \
                patch.object(probe, "runtime_status", side_effect=lambda: refreshed.append(1)), \
                patch.object(probe, "_helper", return_value=(lambda: ("ffmpeg", "ffprobe"), None)):
            result = probe.inspect_source(Data(), dict(mime="audio/wav", sha256="a" * 64), runner=runner)
        self.assertEqual(refreshed, [1])
        self.assertNotEqual(result.get("code"), "probe_unavailable", result)


class ThrottledChecks(unittest.TestCase):
    def test_process_checks_are_rate_limited(self):
        calls = []
        throttled = linked._throttled(lambda: calls.append(1), interval=.05)
        for _ in range(50):
            throttled()
        self.assertEqual(len(calls), 1)
        time.sleep(.06)
        throttled()
        self.assertEqual(len(calls), 2)


class OrphanResume(unittest.TestCase):
    def test_restart_orphan_is_resumed_on_poll_and_retry_requeues_failures(self):
        api, core, actions, pid, media, identity = linked_project(Data())
        data = api.data
        jid = media["ingest_job_id"]
        job = data.get("ingest." + jid)
        # Simulate an app restart during the metadata stage: running, stale heartbeat, no worker.
        job.update(status="running", stage="metadata", progress=0, updated=int(time.time() * 1000) - 10 * 60 * 1000)
        data.put("ingest." + jid, job)
        # A restarted app builds a fresh registry with no live workers.
        with patch.object(linked, "_identity", return_value=identity):
            actions = linked.build(api, core)
        with patch.object(linked, "_identity", return_value=identity), patch.object(linked.threading, "Thread") as worker, \
                patch.object(linked, "original_media_url", return_value=dict(ok=False, url="")):
            polled = actions["imk_media_ingest_get"](jid)
        self.assertTrue(polled["ok"])
        self.assertEqual(polled["item"]["status"], "queued")
        self.assertEqual(polled["item"]["resumed"], 1)
        self.assertTrue(worker.called)
        # A fresh heartbeat means a live worker; it must not be resumed again.
        data.put("ingest." + jid, dict(data.get("ingest." + jid), status="running", updated=int(time.time() * 1000)))
        with patch.object(linked, "_identity", return_value=identity), patch.object(linked.threading, "Thread") as worker, \
                patch.object(linked, "original_media_url", return_value=dict(ok=False, url="")):
            polled = actions["imk_media_ingest_get"](jid)
        self.assertEqual(polled["item"]["status"], "running")
        self.assertFalse(worker.called)
        # Explicit retry of a failed job restarts it and marks the media row queued.
        data.put("ingest." + jid, dict(data.get("ingest." + jid), status="failed", stage="failed", error="x"))
        with patch.object(linked, "_identity", return_value=identity), patch.object(linked.threading, "Thread") as worker:
            retried = actions["imk_media_ingest_retry"](pid, media["id"])
        self.assertTrue(retried["ok"], retried)
        self.assertTrue(retried["changed"])
        self.assertEqual(retried["item"]["status"], "queued")
        self.assertNotIn("error", retried["item"])
        row = next(m for m in core.get_project(pid)["video"]["media"] if m["id"] == media["id"])
        self.assertEqual(row["ingest_status"], "queued")
        self.assertEqual(row["ingest_job_id"], retried["item"]["id"])


class EditedMeanwhile(unittest.TestCase):
    """The person goes on editing while files are linked and read: nothing of either is lost."""

    def setUp(self):
        class Files(Data):
            def put_file(self, path, raw): pass
        self.data = Files()
        self.api = types.SimpleNamespace(data=self.data, plugin_id="fixture", is_enabled=lambda: True, changeset=types.SimpleNamespace(record=lambda **kw: None))
        self.core = contracts.Core(self.api)
        self.pid = contracts.build(self.api, self.core)["imk_project_create"]("Busy")["item"]["id"]
        self.edits = 0
        self.read = self.core.get_project

    def edit(self):
        """Someone else's save. It waits for the project's lock like every save does."""
        def save():
            with self.core._lock(self.pid):
                revision = self.read(self.pid)["revision"]
                self.edits += bool(self.core.save_project(self.pid, dict(note=self.edits + 1), revision, "edit")["ok"])
        worker = threading.Thread(target=save)
        worker.start()
        worker.join(.02)
        return worker

    def busy_reads(self):
        def read(project_id):
            found = self.read(project_id)
            if threading.current_thread() not in self.savers:
                self.savers.append(self.edit())
            return found
        self.savers = []
        return patch.object(self.core, "get_project", side_effect=read)

    def test_files_linked_at_once_and_read_during_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / ("voice %d.wav" % i) for i in range(3)]
            for i, path in enumerate(paths):
                path.write_bytes(b"RIFF" + bytes([i]) * 64)
            seen = dict(ok=True, duration=2.5, has_audio=True, audio_codec="pcm_s16le")
            with patch.object(linked, "runtime_status", return_value=dict(available=True)), \
                    patch.object(linked, "_helper", return_value=(lambda: ("ffmpeg", "ffprobe"), None)), \
                    patch.object(linked, "inspect_source", side_effect=lambda *a, **kw: dict(seen)), \
                    patch.object(linked, "_process", side_effect=lambda argv, check, on_bytes=None, **kw: on_bytes(b"wave")):
                actions = linked.build(self.api, self.core)
                with self.busy_reads():
                    made = [actions["imk_media_link"](self.pid, str(path)) for path in paths]
                    self.assertTrue(all(m["ok"] for m in made), made)
                    until = time.time() + 20
                    while time.time() < until and any(self.data.get("ingest." + m["job"]["id"])["status"] in ("queued", "running") for m in made):
                        time.sleep(.05)
                    for worker in list(self.savers):
                        worker.join(5)
        jobs = [self.data.get("ingest." + m["job"]["id"]) for m in made]
        self.assertEqual([j["status"] for j in jobs], ["completed"] * 3, jobs)
        rows = self.read(self.pid)["video"]["media"]
        self.assertEqual([(r["name"], r["ingest_status"], r["duration"]) for r in rows], [(p.name, "ready", 2.5) for p in paths])
        self.assertGreater(self.edits, 6)
        self.assertEqual(self.read(self.pid)["note"], self.edits)

    def test_amend_answers_like_mutate(self):
        self.assertEqual(self.core.amend("gone", "x", lambda d: d)["code"], "not_found")
        self.assertEqual(self.core.amend("../x", "x", lambda d: d)["code"], "invalid_input")
        refused = self.core.amend(self.pid, "x", lambda d: dict(ok=False, code="source_removed"))
        self.assertEqual(refused, dict(ok=False, code="source_removed"))


class ProxyEncoders(unittest.TestCase):
    def test_hardware_h264_before_vp9(self):
        rows = linked.proxy_encoders({"h264_nvenc", "libvpx-vp9", "libopenh264", "h264_mf"})
        self.assertEqual([r[0] for r in rows], ["h264_nvenc", "h264_mf", "h264_mf_software", "libopenh264", "libvpx-vp9"])
        self.assertEqual(rows[0][1], "mp4")
        self.assertEqual(linked.proxy_encoders(set()), [])

    def test_every_encoder_makes_key_frames_often(self):
        every = {"h264_nvenc", "h264_qsv", "h264_amf", "h264_mf", "h264_videotoolbox", "libx264", "libopenh264", "libvpx-vp9"}
        for row in linked.proxy_encoders(every, alpha=True):
            self.assertLessEqual(int(row[2][row[2].index("-g") + 1]), 30, row[0])
            self.assertEqual(row[2].count("-g"), 1, row[0])


class ShotWindow(unittest.TestCase):
    def test_detect_window_arguments_and_source_seconds(self):
        seen = {}
        def fake_process(argv, check, on_bytes=None, on_line=None, progress=None, timeout=86400):
            seen["argv"] = argv
            on_line("frame:1 pts:30720 pts_time:2.0")
            on_line("lavfi.scene_score=0.7")
            if progress:
                progress(2.0)
        with patch.object(shots, "_process", fake_process):
            seconds = []
            result = shots.detect("ffmpeg", "x.mp4", lambda: None, .3, progress=seconds.append, start=100, end=130)
        argv = seen["argv"]
        self.assertEqual(argv[argv.index("-ss") + 1], "100")
        self.assertEqual(argv[argv.index("-to") + 1], "130")
        self.assertEqual(result["cuts"], [dict(seconds=102.0, score=0.7)])
        self.assertEqual(seconds, [102.0])
        self.assertEqual((result["start"], result["end"]), (100, 130))


if __name__ == "__main__":
    unittest.main()
