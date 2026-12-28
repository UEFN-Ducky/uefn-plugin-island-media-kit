"""The run behind the Export button: every place on its own, so one that fails can run again alone.

Each place goes through the same steps: the normal background export at its size, frame rate and bitrate (shared by
places that need the same file), a second pass only when an MP4 is over the place's size limit, the checks of the
finished file, and its folder.
The state is kept per project under ``export.`` (this PC only, it holds paths).
"""
from __future__ import annotations

import copy
import subprocess
import threading
import time
from fractions import Fraction
from pathlib import Path

from ..edit.ops import resolved
from ..render.spec import digest
from . import fit, pack, platforms, presets, qc

ACTIVE = ("queued", "rendering", "finishing", "checking")
KEY = "export.delivery."
CLOSED = "Ducky was closed before this file was done."


class Stopped(Exception):
    pass


def sequence_of(project, sequence_id):
    """The video as the export sees it, with the videos inside it: an edit in one of those counts too."""
    seq = resolved(project.get("video") or {}, sequence_id)
    if not seq:
        raise ValueError("This video is gone. Choose another one.")
    return seq


def signature(seq):
    return digest([seq.get(k) for k in ("clips", "lanes", "inPt", "outPt", "aspect", "audio", "captions", "fps")])


class Batches:
    def __init__(self, api, core, actions, tools=fit.managed_tools, wait=1.0):
        self.api, self.core, self.actions, self.data, self.tools, self.wait = api, core, actions, core.data, tools, wait
        self.lock, self.making, self.work = threading.RLock(), threading.Lock(), threading.Lock()
        self.live, self.stops, self.renders, self.closed = {}, {}, {}, False

    # ---- state ----
    def load(self, pid):
        """The project's run; a step that was going when Ducky closed is over."""
        with self.lock:
            if pid not in self.live:
                doc = copy.deepcopy(self.data.get(KEY + pid) or {})
                doc = dict(folder=doc.get("folder", ""), items=doc.get("items") if isinstance(doc.get("items"), dict) else {})
                for item in doc["items"].values():
                    if item.get("status") in ACTIVE:
                        item.update(status="failed", error=CLOSED)
                self.live[pid] = doc
            return self.live[pid]

    def put(self, pid, place, store=True, **values):
        with self.lock:
            doc = self.load(pid)
            if place in doc["items"]:
                doc["items"][place].update(values)
            if store and not self.closed:
                self.data.put(KEY + pid, copy.deepcopy(doc))

    def status(self, pid):
        project = self.core.get_project(pid)
        if not project:
            raise ValueError("Project not found.")
        with self.lock:
            doc = copy.deepcopy(self.load(pid))
        for item in doc["items"].values():
            try:
                item["stale"] = signature(sequence_of(project, item["row"]["sequence_id"])) != item["sig"]
            except ValueError:
                item["stale"] = True
            item["missing"] = item["status"] == "succeeded" and not Path(item.get("path") or "?").is_file()
        return dict(items=doc["items"], folder=doc["folder"], running=sum(i["status"] in ACTIVE for i in doc["items"].values()))

    # ---- commands ----
    def export(self, pid, places, contexts=None):
        project = self.core.get_project(pid)
        if not project:
            raise ValueError("Project not found.")
        stored = self.data.get("delivery." + pid) or {}
        rows = {r["place"]: r for r in stored.get("rows") or []}
        if not rows:
            raise ValueError("No places are chosen yet. Set them with imk_delivery_rows.")
        wanted = list(dict.fromkeys(places or rows))
        unknown = [p for p in wanted if p not in rows]
        if unknown:
            raise ValueError("Not in this project's list: " + ", ".join(map(str, unknown)) + ".")
        if contexts is not None and not isinstance(contexts, dict):
            raise ValueError("render_contexts is an object with one entry per sequence.")
        with self.lock:
            doc = self.load(pid)
            wanted = [p for p in wanted if (doc["items"].get(p) or {}).get("status") not in ACTIVE]
            for place in wanted:
                sequence_of(project, rows[place]["sequence_id"])
            # A run that replaces everything gets its own folder; a single place joins the others.
            done = {p for p, i in doc["items"].items() if i.get("status") == "succeeded" and p in rows}
            if wanted and (not doc["folder"] or done <= set(wanted)):
                doc["folder"] = "%s_r%03d" % (pack.word(project.get("name")) or "video", project["revision"])
            doc["items"] = {p: i for p, i in doc["items"].items() if p in rows}
            for place in wanted:
                doc["items"][place] = dict(row=dict(rows[place]), sig="", status="queued", progress=0, error="", path="", size=0, files=[], findings=[], job_id="")
                self.stops[(pid, place)] = threading.Event()
            if wanted:
                self.data.put(KEY + pid, copy.deepcopy(doc))
        for place in wanted:
            threading.Thread(target=self.run, args=(pid, place, (contexts or {}).get(rows[place]["sequence_id"]), dict(stored.get("texts") or {})),
                             daemon=True, name="imk-delivery").start()
        return self.status(pid)

    def stop(self, pid, place=""):
        with self.lock:
            for (owner, name), event in self.stops.items():
                if owner == pid and (not place or name == place):
                    event.set()
        return self.status(pid)

    def close(self):
        with self.lock:
            self.closed = True
            for event in self.stops.values():
                event.set()

    # ---- one place ----
    def run(self, pid, place, context, texts):
        stop = self.stops[(pid, place)]
        scope = self.scope()

        def check():
            if stop.is_set() or self.scope() != scope:
                raise Stopped()
        try:
            job = self.render(pid, place, context, check)
            with self.work:  # one second pass or check at a time: both use the whole encoder or decoder
                check()
                self.finish(pid, place, job, texts, stop, check)
        except (Stopped, InterruptedError):
            self.release(pid, place)
            if self.scope() == scope:
                self.put(pid, place, status="cancelled")
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.put(pid, place, status="failed", error=str(exc) if isinstance(exc, ValueError) else "The files could not be written to the export folder.")
        except Exception as exc:
            self.api.log("Delivery %s: %s: %s" % (place, type(exc).__name__, exc))
            self.put(pid, place, status="failed", error="Something went wrong in this delivery. Try again.")

    def scope(self):
        read = getattr(self.data, "scope", None)
        got = read() if callable(read) else {}
        return got.get("kind"), got.get("spaceId") or got.get("teamId")

    def call(self, name, *args, **kwargs):
        got = self.actions[name](*args, **kwargs)
        if not got.get("ok"):
            raise ValueError(got.get("error") or "The export was refused (%s)." % (got.get("code") or name))
        return got

    def output(self, job):
        """The finished file of an export in the render cache, or None."""
        if job["status"] != "succeeded" or not job.get("outputs"):
            return None
        path = (self.data.get("asset." + str(job["outputs"][0].get("asset_ref"))) or {}).get("local_output_path")
        return Path(path) if path and Path(path).is_file() else None

    def measured(self, pid, sequence_id):
        """The project with every used recording measured, as the Export button does."""
        project = self.core.get_project(pid)
        probe = self.actions.get("imk_media_probe")
        used = {c.get("mediaId") for c in sequence_of(project, sequence_id).get("clips") or []}
        for m in (project.get("video") or {}).get("media") or []:
            if probe and m.get("id") in used and (m.get("kind") in ("video", "audio") and not isinstance(m.get("has_audio"), bool)
                                                 or m.get("kind") == "video" and not m.get("fps")):
                probe(project_id=pid, media_id=m["id"], expected_revision=self.core.get_project(pid)["revision"], origin_id="delivery")
        return self.core.get_project(pid)

    def render(self, pid, place, context, check):
        """The shared export for this picture: found when it is already there or on its way, else started."""
        row = self.load(pid)["items"][place]["row"]
        with self.making:
            check()
            project = self.measured(pid, row["sequence_id"])
            sig = signature(sequence_of(project, row["sequence_id"]))
            fps, bitrate = row.get("fps", 0), row.get("video_bitrate", 0)
            key = (pid, row["sequence_id"], row["kind"], row["resolution"], fps, bitrate, sig)
            job = None
            if key in self.renders:
                got = self.actions["imk_render_get"](self.renders[key])
                if got.get("ok") and (got["item"]["status"] in ("queued", "running") or self.output(got["item"])):
                    job = got["item"]
            if job is None:
                if context is None:
                    from ..automation.export import DEFAULT_RENDER_CONTEXT
                    context = copy.deepcopy(DEFAULT_RENDER_CONTEXT)
                job = self.call("imk_render_create", project_id=pid, sequence_id=row["sequence_id"], kind=row["kind"],
                                expected_revision=project["revision"], origin_id="delivery", render_context=context, resolution=row["resolution"],
                                fps=fps, video_bitrate=bitrate)["item"]
                try:
                    self.call("imk_render_background_start", job["id"])
                except ValueError:
                    self.actions["imk_render_cancel"](job["id"])
                    raise
                self.renders[key] = job["id"]
            self.put(pid, place, sig=sig, job_id=job["id"], revision=project["revision"])
        while True:
            check()
            job = self.call("imk_render_get", job["id"])["item"]
            if job["status"] == "succeeded":
                if not self.output(job):
                    raise ValueError("The finished export is no longer on this PC. Try again.")
                return job
            if job["status"] == "cancelled":
                raise Stopped()
            if job["status"] in ("failed", "interrupted"):
                raise ValueError((job.get("error") or {}).get("message") or "The export failed.")
            self.put(pid, place, store=False, status="rendering" if job["status"] == "running" else "queued", progress=job.get("progress") or 0)
            self.stops[(pid, place)].wait(self.wait)

    def release(self, pid, place):
        """Stop the export too, unless another place still waits for it."""
        with self.lock:
            items = self.load(pid)["items"]
            mine = (items.get(place) or {}).get("job_id")
            shared = any(p != place and i.get("job_id") == mine and i["status"] in ACTIVE and not self.stops[(pid, p)].is_set() for p, i in items.items())
        if mine and not shared:
            self.actions["imk_render_cancel"](mine)

    def cover(self, pid, place, tall, folder, stem, video, duration, ffmpeg):
        """The project's artwork in the shape of the video, else a frame of the video."""
        from ..media import read_chunk_bytes
        key = ("port" if tall else "land") + ("Art" if place == "epic_discover" else "Logo")
        got = self.actions["imk_artwork_exports"](project_id=pid) if "imk_artwork_exports" in self.actions else {}
        for row in got.get("items") or [] if got.get("ok") else []:
            asset = self.data.get("asset." + str(row.get("asset_ref"))) or {}
            if row.get("key") == key and asset.get("chunks"):
                raw = b"".join(read_chunk_bytes(self.data, c) or b"" for c in asset["chunks"])
                if len(raw) == asset.get("size"):
                    return pack.put(folder / (stem + "_cover" + (".png" if raw[:4] == b"\x89PNG" else ".jpg")), raw), True
        return pack.frame(ffmpeg, video, folder / (stem + "_cover.jpg"), duration / 3), False

    def smaller(self, rule, row, out, seconds, pair, encoders, source, video, progress, stop):
        """An MP4 over the place's size limit, written again to fit. False: it fits already, or it would look too bad."""
        limit = next((r["value"] for r in rule["rules"] if r["field"] == "bytes" and r["op"] == "max"), 0)
        if row["kind"] != "mp4" or not limit or source.stat().st_size <= limit:
            return False
        budget = presets.size_budget(limit, seconds, 256000, out["width"], out["height"], float(Fraction(out["fps"])))
        if not budget["quality_ok"]:
            return False
        # An encoder may overshoot an average, most of all in a short video: lower twice before giving up.
        for share in (1, .75, .5):
            try:
                fit.write(pair, encoders, source, video, 0, int(budget["video_bitrate"] * share), progress, stop)
            except ValueError:
                return False  # the whole file is delivered and its checks say that it is too big
            if video.stat().st_size <= limit:
                return True
        return False

    def finish(self, pid, place, job, texts, stop, check):
        rule, request = platforms.get(place), job["request"]
        with self.lock:
            item, campaign = dict(self.load(pid)["items"][place]), self.load(pid)["folder"]
        row, start = item["row"], request["range"]["start"]
        (ffmpeg, ffprobe), encoders = self.tools()
        root = Path(self.call("imk_export_folder")["folder"]) / campaign
        folder = root / pack.word(rule["label"])
        folder.mkdir(parents=True, exist_ok=True)
        project, seq, out = self.core.get_project(pid) or {}, request["sequence"], request["output"]
        fps, bitrate = row.get("fps", 0), row.get("video_bitrate", 0)
        stem = pack.file_stem(project.get("name"), request["source"]["revision"], seq.get("name"), out["width"], out["height"],
                              seq.get("lang") if isinstance(seq.get("lang"), str) else "", fps, bitrate)
        video = folder / (stem + "." + out["container"])
        self.put(pid, place, status="finishing", progress=0)
        source = self.output(job)
        if not self.smaller(rule, row, out, request["range"]["duration"], (ffmpeg, ffprobe), encoders, source, video,
                            lambda v: self.put(pid, place, store=False, progress=v), stop):
            pack.copy(source, video)
        check()
        self.put(pid, place, status="checking")
        real = fit.measure(ffprobe, video)
        findings, sound = qc.inspect(ffmpeg, video, real["duration"], bool(real["audio_codec"]), start)
        tracks, spoken = qc.captions(seq, start, request["range"]["end"])
        captions = []
        for i, track in enumerate(tracks):
            lang = pack.word(track["lang"])
            name = stem + ("_" + lang if lang else "") + ("_%d" % (i + 1) if any(t["lang"] == track["lang"] for t in tracks[:i]) else "")
            captions += [pack.put(folder / (name + "." + form), track[form]) for form in ("srt", "vtt")]
        cover, own = self.cover(pid, place, real["height"] > real["width"], folder, stem, video, real["duration"], ffmpeg)
        if not own:
            findings.append(qc.finding("cover", "The cover is a frame of the video. Make one in Thumbnails." if cover else "There is no cover. Make one in Thumbnails.", severity="review"))
        post = "\n\n".join(t for t in (texts.get("title"), texts.get("description"), texts.get("tags")) if t)
        facts = dict(qc.timeline_facts(request), width=real["width"], height=real["height"], duration=real["duration"], fps=real["fps"], bytes=real["size"],
            container=out["container"], video_codec=real["codec"], audio_codec=real["audio_codec"], audio_rate=real["audio_rate"], channels=real["channels"])
        if real["video_bitrate"]:
            facts["video_bitrate"] = real["video_bitrate"]
        if post:
            facts["post_text"] = len(post)
        sheets = [c for c in captions if c.suffix == ".vtt"]
        if sheets:
            facts.update(caption_format="vtt", caption_bytes=max(c.stat().st_size for c in sheets))
        # A text or caption rule says nothing about a delivery that has none.
        absent = ({"post_text"} if not post else set()) | ({"caption_format", "caption_bytes"} if not sheets else set())
        findings = spoken + findings + [f for f in platforms.check(place, facts)["findings"] if f["field"] not in absent]
        files = [video] + ([cover] if cover else []) + captions
        if post:
            files.append(pack.put(folder / "text.txt", post + "\n"))
        media = dict(name=video.name, width=real["width"], height=real["height"], duration=real["duration"], fps=real["fps"], size=real["size"])
        files.append(pack.put(folder / "checklist.txt", pack.checklist(rule, seq.get("name") or "Video", media, [cover.name] if cover else [], [c.name for c in captions], bool(post), findings, start)))
        check()
        listed = [dict(name=folder.name + "/" + f.name, size=f.stat().st_size, sha256=pack.sha256(f)) for f in files]
        self.put(pid, place, status="succeeded", progress=100, path=str(video), size=real["size"], files=listed, findings=findings,
                 media=dict(media, **sound), video=seq.get("name") or "", revision=request["source"]["revision"], finished=int(time.time() * 1000))
        with self.lock:
            # The list imk_export_reveal opens files from.
            record = dict(self.data.get("export.saved") or {})
            record["delivery.%s.%s" % (pid, place)] = str(video)
            self.data.put("export.saved", record)
            items = self.load(pid)["items"]
            pack.manifest(root / "manifest.json", campaign, [dict(place=p, label=platforms.get(p)["label"], video=i["video"], revision=i["revision"], media=i["media"],
                files=i["files"], findings=i["findings"], finished=i["finished"]) for p, i in items.items() if i["status"] == "succeeded" and Path(i["path"]).parent.parent == root])
