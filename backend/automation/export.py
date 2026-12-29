"""Saved-sequence export orchestration shared by MCP, RPC and workflow nodes."""
import time
from ..gateway.exports import wrap_export_actions

MAX_WAIT_SECONDS = 100  # the app gives a tool up after two minutes, though the export goes on
# Text clips need the theme colours their tokens stand for. The panel sends the live theme; an
# agent calling this tool usually sends nothing, so the dark theme's colours are used and the
# server measures the text itself (render.context.complete).
DEFAULT_RENDER_CONTEXT = dict(version=1, fonts=[], text_metrics=[], colors={
    "bg": [10, 10, 12, 1], "fg-inverse": [255, 255, 255, 1], "amber": [255, 176, 0, 1],
    "blue": [60, 140, 255, 1], "green": [60, 200, 120, 1], "red": [230, 70, 70, 1], "border-light": [60, 60, 70, 1]})


def build(api, core, actions):
    lifecycle = wrap_export_actions(actions)

    def imk_export_sequence(project_id="", sequence_id="", kind="webm",
                            expected_revision=None, render_context=None,
                            job_id="", wait_seconds=0, resolution=0, save_to="", fps=0, video_bitrate=0):
        """Export a sequence (trailer or gameplay video) as an MP4, WebM or ProRes MOV file: starts or resumes a background render and returns the files when done. fps and video_bitrate as in imk_render_create (0 = the recording's own rate, best quality)."""
        if isinstance(wait_seconds, str) and wait_seconds.isascii() and wait_seconds.isdecimal():
            wait_seconds = int(wait_seconds)
        if type(wait_seconds) is not int or not 0 <= wait_seconds <= 3600:
            return dict(ok=False, code="invalid_arguments", error="Wait seconds must be an integer in 0..3600.")
        # One call never waits longer than the panel transport keeps a request open;
        # a still-running job comes back with job_id and the caller resumes.
        wait_seconds = min(wait_seconds, MAX_WAIT_SECONDS)
        if not isinstance(job_id, str):
            return dict(ok=False, code="invalid_arguments")
        if not job_id:
            # Require a saved revision; never export an implicit mutable current target.
            if expected_revision is None:
                return dict(ok=False, code="missing_arguments", error="Supply the saved project, sequence and revision.")
            # Clips whose audio details were never verified (uploaded music, voice-overs) are probed
            # first, as the panel's Export button does; the revision moves with each probe.
            probe = actions.get("imk_media_probe")
            project = core.get_project(project_id) if probe else None
            if project and project.get("revision") == expected_revision:
                video = project.get("video") or {}
                seq = next((q for q in video.get("seqs", []) if q.get("id") == sequence_id), None) or {}
                used = {c.get("mediaId") for c in (seq.get("clips") if seq.get("id") != video.get("seqCur") else video.get("clips")) or [] if c.get("mediaId")}
                for m in video.get("media", []):
                    if m.get("id") in used and m.get("kind") in ("video", "audio") and not isinstance(m.get("has_audio"), bool):
                        probed = probe(project_id=project_id, media_id=m["id"], expected_revision=expected_revision)
                        if probed.get("ok") and probed.get("revision") is not None:
                            expected_revision = probed["revision"]
            if render_context is None:
                render_context = {**DEFAULT_RENDER_CONTEXT, "colors": dict(DEFAULT_RENDER_CONTEXT["colors"])}
            created = lifecycle["imk_render_create"](project_id=project_id, sequence_id=sequence_id,
                kind=kind, expected_revision=expected_revision, render_context=render_context, resolution=resolution,
                **{key: value for key, value in dict(fps=fps, video_bitrate=video_bitrate).items() if value})
            if created.get("ok") is not True:
                return created
            job_id = created["item"]["id"]
        observed = lifecycle["imk_render_get"](job_id=job_id)
        if observed.get("ok") is not True:
            return observed
        job = observed["item"]
        if project_id and job["project_id"] != project_id:
            return dict(ok=False, code="job_target_mismatch", job_id=job_id)
        if sequence_id and job["sequence_id"] != sequence_id:
            return dict(ok=False, code="job_target_mismatch", job_id=job_id)
        if job["status"] in ("queued", "interrupted"):
            started = lifecycle["imk_render_background_start"](job_id=job_id)
            if started.get("ok") is not True:
                # A job that can never start must not sit in the queue looking busy.
                if actions.get("imk_render_cancel"):
                    try:
                        actions["imk_render_cancel"](job_id=job_id)
                    except Exception:
                        pass
                return dict(started, job_id=job_id, status_tool="imk_render_get", cancel_tool="imk_render_cancel")
        deadline = time.monotonic() + wait_seconds
        while True:
            observed = lifecycle["imk_render_get"](job_id=job_id)
            if observed.get("ok") is not True:
                return observed
            job = observed["item"]
            if job["status"] in ("succeeded", "failed", "cancelled") or time.monotonic() >= deadline:
                break
            time.sleep(min(.25, max(0, deadline-time.monotonic())))
        result = dict(ok=job["status"] not in ("failed", "cancelled"), job_id=job_id,
            status=job["status"], item=job, files=[], status_tool="imk_render_get",
            cancel_tool="imk_render_cancel", resume_tool="imk_export_sequence")
        if job["status"] == "succeeded":
            for output in job.get("outputs", []):
                aid = output.get("asset_ref")
                fetched = actions["imk_asset_get"](asset_id=aid)
                if fetched.get("ok") is not True:
                    return dict(ok=False, code="artifact_unavailable", job_id=job_id, files=[])
                manifest = fetched.get("item") or fetched.get("manifest")
                if not isinstance(manifest, dict) or manifest.get("sha256") != output.get("sha256"):
                    return dict(ok=False, code="artifact_mismatch", job_id=job_id, files=[])
                result["files"].append(dict(name=manifest.get("name"), asset_ref=aid,
                    mime=manifest.get("mime"), size=manifest.get("size"), sha256=manifest.get("sha256"),
                    manifest=manifest, download_tool="imk_asset_get"))
            if not result["files"]:
                return dict(ok=False, code="artifact_unavailable", job_id=job_id, files=[])
        elif job["status"] in ("failed", "cancelled"):
            result["code"] = job["status"]
            result["error"] = (job.get("error") or {}).get("message") or "The export was " + job["status"] + "."
        if job["status"] == "failed":
            result["text"] = "Export failed: " + result["error"]
        elif job["status"] in ("queued", "running"):
            result["text"] = ("Export " + job["status"] + " at " + str(int(job.get("progress") or 0)) + "%; call imk_export_sequence again with job_id="
                + job_id + " (each call waits at most " + str(MAX_WAIT_SECONDS) + " s).")
        else:
            result["text"] = "Export " + job["status"] + "; " + str(len(result["files"])) + " verified file references."
        if job["status"] == "succeeded" and save_to and actions.get("imk_export_save"):
            saved = actions["imk_export_save"](job_id=job_id, folder="" if save_to == "default" else save_to)
            result["saved"] = saved
            if saved.get("ok"):
                result["text"] += " Saved to " + saved["path"] + "."
        return result

    return {"imk_export_sequence": imk_export_sequence}
